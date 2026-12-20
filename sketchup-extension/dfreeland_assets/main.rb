# frozen_string_literal: true
#
# 3DFreeland Free 3D Assets — SketchUp extension entry point.
#
# Registers the Extensions menu items and toolbar, opens the HtmlDialog asset
# browser, and wires JavaScript ↔ Ruby callbacks:
#
#   JS → Ruby : df_ready, df_refresh, df_import, df_open_url, df_open_folder, df_clear_cache
#   Ruby → JS : DFreelandBridge.onCatalog / onProgress / onImportResult / onCacheInfo
#
# SketchUp 2017+ (UI::HtmlDialog, Sketchup::Http::Request).
# OBJ + MTL + 2K textures import on every desktop version; GLB needs 2024.0+.

require 'sketchup.rb'
require 'json'
require File.join(File.dirname(__FILE__), 'api_client')
require File.join(File.dirname(__FILE__), 'importer')

module DFreelandAssets
  DIALOG_TITLE = '3DFreeland Free 3D Assets'
  DIALOG_PREFS_KEY = 'dfreeland_assets_browser'
  ALLOWED_URL_HOSTS = %w[
    raw.githubusercontent.com
    github.com
    hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site
    creativecommons.org
    hanpan-rest-arcade.blogspot.com
  ].freeze
  CATALOG_STALE_SECONDS = 24 * 60 * 60

  # ---------------------------------------------------------------------------
  #  SketchupTransport — Sketchup::Http::Request wrapper (async, main thread)
  # ---------------------------------------------------------------------------
  class SketchupTransport
    def initialize
      @requests = []
    end

    def get(url, headers = {}, &callback)
      request = Sketchup::Http::Request.new(url.to_s)
      begin
        merged = { 'User-Agent' => USER_AGENT, 'Accept' => '*/*' }
        merged = merged.merge(headers) if headers.is_a?(Hash)
        request.headers = merged
      rescue StandardError
        # headers assignment is optional
      end
      @requests << request
      request.start do |req, response|
        @requests.delete(req)
        code = 0
        begin
          code = response.status_code.to_i if response && response.respond_to?(:status_code)
        rescue StandardError
          code = 0
        end
        ok = req.status == Sketchup::Http::STATUS_SUCCESS && code >= 200 && code < 300
        payload = if ok
                    { 'ok' => true, 'code' => code, 'body' => response.body, 'error' => '' }
                  else
                    { 'ok' => false, 'code' => code, 'body' => nil,
                      'error' => "HTTP #{code} (status #{req.status})" }
                  end
        callback.call(payload) if callback
      end
      request
    rescue StandardError => e
      callback.call({ 'ok' => false, 'code' => 0, 'body' => nil, 'error' => "#{e.class}: #{e.message}" }) if callback
      nil
    end
  end

  class << self
    attr_reader :dialog, :last_result

    # -------------------------------------------------------------------------
    #  Registration
    # -------------------------------------------------------------------------
    def setup
      return if @setup_done
      @setup_done = true
      add_menu
      add_toolbar
    end

    def add_menu
      menu = UI.menu('Extensions')
      menu.add_item('3DFreeland: 무료 3D 에셋 브라우저') { open_dialog }
      menu.add_item('3DFreeland: 카탈로그 새로고침') { refresh_catalog_from_menu }
      menu.add_separator
      @submenu = menu.add_submenu('3DFreeland Free 3D Assets')
      @submenu.add_item('에셋 브라우저 열기') { open_dialog }
      @submenu.add_item('캐시 폴더 열기') { UI.openURL("file://#{Cache.root}") }
      @submenu.add_item('캐시 비우기 (모델 파일은 유지)') { clear_cache_from_menu }
    end

    def add_toolbar
      cmd = UI::Command.new('3DFreeland 에셋 브라우저') { open_dialog }
      cmd.tooltip = '3DFreeland Free 3D Assets — 무료 3D 에셋 검색·원클릭 임포트'
      cmd.status_bar_text = '3DFreeland 무료 3D 에셋(CC BY 4.0)을 검색해 모델로 임포트합니다'
      cmd.menu_text = '3DFreeland 에셋 브라우저'
      icon_small = File.join(__dir__, 'icons', 'toolbar_icon.png')
      icon_large = File.join(__dir__, 'icons', 'toolbar_icon_large.png')
      cmd.small_icon = icon_small if File.file?(icon_small)
      cmd.large_icon = icon_large if File.file?(icon_large)
      toolbar = UI::Toolbar.new('3DFreeland')
      toolbar.add_item(cmd)
      toolbar.restore if toolbar.respond_to?(:restore)
      @toolbar = toolbar
    end

    # -------------------------------------------------------------------------
    #  Dialog
    # -------------------------------------------------------------------------
    def open_dialog
      setup
      if @dialog && @dialog.visible?
        @dialog.bring_to_front
        return @dialog
      end
      create_dialog
      @dialog.show
      @dialog
    end

    def create_dialog
      @dialog = UI::HtmlDialog.new(
        :dialog_title => DIALOG_TITLE,
        :preferences_key => DIALOG_PREFS_KEY,
        :scrollable => true,
        :resizable => true,
        :width => 1200,
        :height => 840,
        :min_width => 900,
        :min_height => 580,
        :style => UI::HtmlDialog::STYLE_DIALOG
      )
      @dialog.set_file(File.join(__dir__, 'html', 'browser.html'))
      register_callbacks(@dialog)
      @dialog.set_on_closed { @dialog = nil }
      @dialog
    end

    def register_callbacks(dialog)
      dialog.add_action_callback('df_ready') do |_ctx|
        on_ready(dialog)
      end
      dialog.add_action_callback('df_refresh') do |_ctx|
        refresh_catalog(dialog)
      end
      dialog.add_action_callback('df_store_catalog') do |_ctx, text|
        on_store_catalog(dialog, text)
      end
      dialog.add_action_callback('df_import') do |_ctx, payload|
        on_import(dialog, payload)
      end
      dialog.add_action_callback('df_open_url') do |_ctx, url|
        open_external_url(url)
      end
      dialog.add_action_callback('df_open_folder') do |_ctx, asset_id|
        open_cache_folder(asset_id)
      end
      dialog.add_action_callback('df_clear_cache') do |_ctx|
        Cache.clear!
        send_to_dialog(dialog, 'onCacheInfo', cache_info)
      end
      dialog.add_action_callback('df_cancel') do |_ctx|
        cancel_import(dialog)
      end
    end

    def on_ready(dialog)
      cached = Cache.read_catalog
      if cached
        push_catalog(dialog, cached['text'], cached['meta'], 'cache', '')
      else
        send_to_dialog(dialog, 'onCatalog', '', {}, 'none', '')
      end
      stale = cached.nil? || catalog_age_seconds(cached['meta']) > CATALOG_STALE_SECONDS
      refresh_catalog(dialog) if stale
    end

    def catalog_age_seconds(meta)
      fetched = meta.is_a?(Hash) ? meta['fetched_at'].to_s : ''
      return Float::INFINITY if fetched.empty?
      Time.now.utc - Time.iso8601(fetched)
    rescue StandardError
      Float::INFINITY
    end

    def on_store_catalog(dialog, text)
      saved = Cache.save_catalog(text.to_s)
      if saved
        push_catalog(dialog, saved['text'], saved['meta'], 'network', '')
      else
        send_to_dialog(dialog, 'onCatalog', '', {}, 'none', '카탈로그 JSON 형식이 올바르지 않습니다')
      end
    end

    def refresh_catalog_from_menu
      setup
      unless @dialog && @dialog.visible?
        open_dialog
        return
      end
      refresh_catalog(@dialog)
    end

    def refresh_catalog(dialog)
      return if @catalog_loading
      @catalog_loading = true
      send_to_dialog(dialog, 'onCatalogLoading', {})
      transport = (@transport ||= SketchupTransport.new)
      @catalog_request = transport.get(API_URL) do |res|
        UI.start_timer(0, false) do
          begin
            @catalog_loading = false
            if res && res['ok']
              saved = Cache.save_catalog(res['body'].to_s)
              if saved
                push_catalog(dialog, saved['text'], saved['meta'], 'network', '')
              else
                fallback_to_cache(dialog, '카탈로그 JSON 형식이 올바르지 않습니다')
              end
            else
              fallback_to_cache(dialog, res ? res['error'].to_s : '응답 없음')
            end
          rescue StandardError => e
            @catalog_loading = false
            fallback_to_cache(dialog, e.message)
          end
        end
      end
    end

    def fallback_to_cache(dialog, error)
      cached = Cache.read_catalog
      if cached
        push_catalog(dialog, cached['text'], cached['meta'], 'cache', error)
      else
        send_to_dialog(dialog, 'onCatalog', '', {}, 'none', error)
      end
    end

    def push_catalog(dialog, text, meta, source, error)
      send_to_dialog(dialog, 'onCatalog', text.to_s, meta || {}, source.to_s, error.to_s)
    end

    def cache_info
      cached = Cache.read_catalog
      {
        'cache_dir' => Cache.root,
        'catalog_count' => cached ? Catalog.count(cached['data']) : 0,
        'fetched_at' => cached ? (cached['meta']['fetched_at'] || '') : ''
      }
    end

    # -------------------------------------------------------------------------
    #  Import
    # -------------------------------------------------------------------------
    def on_import(dialog, payload)
      if @active_importer
        send_to_dialog(dialog, 'onImportResult',
                       'ok' => false, 'asset_id' => '', 'error' => '이미 다른 에셋을 임포트하는 중입니다. 완료 후 다시 시도해 주세요.')
        return
      end
      asset = parse_payload(payload)
      unless asset && asset['id'].is_a?(String) && !asset['id'].strip.empty?
        send_to_dialog(dialog, 'onImportResult', 'ok' => false, 'asset_id' => '', 'error' => '에셋 정보를 읽을 수 없습니다')
        return
      end
      model = Sketchup.active_model
      unless model
        send_to_dialog(dialog, 'onImportResult', 'ok' => false, 'asset_id' => asset['id'], 'error' => '열려 있는 SketchUp 모델이 없습니다')
        return
      end
      @transport ||= SketchupTransport.new
      @active_importer = AssetImporter.new(
        model: model,
        transport: @transport,
        progress: ->(p) { send_to_dialog(dialog, 'onProgress', p) },
        defer: ->(&blk) { UI.start_timer(0, false) { blk.call } }
      )
      importer = @active_importer
      importer.start(asset) do |result|
        @active_importer = nil
        @last_result = result
        puts "[3DFreeland] import #{result['ok'] ? 'OK' : 'FAILED'} — #{asset['id']}: #{result['ok'] ? result['entity_name'] : result['error']}"
        send_to_dialog(dialog, 'onImportResult', result)
      end
    end

    def cancel_import(dialog)
      if @active_importer
        @active_importer.cancel
        send_to_dialog(dialog, 'onProgress', 'phase' => 'cancel', 'message' => '취소 요청 — 현재 파일이 끝나면 중단합니다')
      else
        send_to_dialog(dialog, 'onProgress', 'phase' => 'idle', 'message' => '진행 중인 작업이 없습니다')
      end
    end

    def parse_payload(payload)
      return payload if payload.is_a?(Hash)
      text = payload.to_s
      return nil if text.strip.empty?
      parsed = JSON.parse(text)
      parsed.is_a?(Hash) ? parsed : nil
    rescue JSON::ParserError
      nil
    end

    # -------------------------------------------------------------------------
    #  Misc callbacks
    # -------------------------------------------------------------------------
    def open_external_url(url)
      begin
        uri = URI.parse(url.to_s)
        return UI.messagebox('허용되지 않는 주소입니다.') unless uri.is_a?(URI::HTTPS) && ALLOWED_URL_HOSTS.include?(uri.host)
        UI.openURL(uri.to_s)
      rescue URI::InvalidURIError
        UI.messagebox('주소를 읽을 수 없습니다.')
      end
    end

    def open_cache_folder(asset_id)
      dir = asset_id.to_s.empty? ? Cache.root : Cache.model_dir(asset_id)
      dir = Cache.root unless File.directory?(dir)
      UI.openURL("file://#{dir}")
    end

    def clear_cache_from_menu
      Cache.clear!
      UI.messagebox('3DFreeland 캐시를 비웠습니다. (다운로드한 모델 파일은 유지)')
    end

    def send_to_dialog(dialog, fn_name, *args)
      return unless dialog
      begin
        return unless dialog.visible?
        json_args = args.map { |a| JSON.generate(a) }.join(', ')
        script = "window.DFreelandBridge && window.DFreelandBridge.#{fn_name}(#{json_args});"
        dialog.execute_script(script)
      rescue StandardError => e
        puts "[3DFreeland] execute_script #{fn_name} failed: #{e.class}: #{e.message}"
      end
    end
  end
end

unless file_loaded?(__FILE__)
  DFreelandAssets.setup
  file_loaded(__FILE__)
end
