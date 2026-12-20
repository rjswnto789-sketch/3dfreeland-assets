# frozen_string_literal: true
#
# 3DFreeland Free 3D Assets — catalog, search, cache and HTTP helpers.
#
# This file is pure Ruby (no SketchUp API calls) so the whole logic can be
# unit-tested outside SketchUp against the real api/v1/assets.json.

require 'json'
require 'fileutils'
require 'digest'
require 'net/http'
require 'uri'
require 'time'

module DFreelandAssets
  ADDON_VERSION = '1.0.0' unless defined?(ADDON_VERSION)
  API_URL = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/api/v1/assets.json' unless defined?(API_URL)
  RAW_BASE = 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main' unless defined?(RAW_BASE)
  REPO_URL = 'https://github.com/rjswnto789-sketch/3dfreeland-assets' unless defined?(REPO_URL)
  SITE_URL = 'https://hanpan-free-assets.qlxmwhhihpalvhih.chatgpt.site' unless defined?(SITE_URL)
  LICENSE_URL = 'https://creativecommons.org/licenses/by/4.0/' unless defined?(LICENSE_URL)
  ATTRIBUTION_DEFAULT = '3DFreeland — https://hanpan-rest-arcade.blogspot.com/' unless defined?(ATTRIBUTION_DEFAULT)
  USER_AGENT = "3DFreeland-SketchUp-Extension/#{ADDON_VERSION}" unless defined?(USER_AGENT)
  CACHE_DIR_NAME = '3DFreeland' unless defined?(CACHE_DIR_NAME)
  MAX_IMPORT_BYTES = 260 * 1024 * 1024 unless defined?(MAX_IMPORT_BYTES)

  # ---------------------------------------------------------------------------
  #  Catalog: pure functions over api/v1/assets.json
  # ---------------------------------------------------------------------------
  module Catalog
    SORT_MODES = %w[relevance triangles_asc triangles_desc name quality newest].freeze
    IMPORTABLE_FORMATS = %w[OBJ DAE STL GLB GLTF].freeze

    module_function

    def hash_of(value)
      value.is_a?(Hash) ? value : {}
    end

    def array_of(value)
      value.is_a?(Array) ? value : []
    end

    def str(value, default = '')
      return default if value.nil?
      value.is_a?(String) ? value : value.to_s
    end

    def to_i(value, default = 0)
      case value
      when Integer then value
      when Float then value.round
      when true then 1
      when false then 0
      when String
        s = value.strip
        return s.to_i if s =~ /\A-?\d+\z/
        return s.to_f.round if s =~ /\A-?\d+\.\d+\z/
        default
      else default
      end
    end

    def to_f(value, default = 0.0)
      case value
      when Numeric then value.to_f
      when String
        value.strip =~ /\A-?\d+(?:\.\d+)?\z/ ? value.to_f : default
      else default
      end
    end

    def safe_id(value)
      out = str(value).gsub(/[^A-Za-z0-9._-]/, '_')
      out.empty? ? 'asset' : out
    end

    def parse_json(text)
      return nil if text.nil? || !text.is_a?(String) || text.strip.empty?
      data = JSON.parse(text)
      return nil unless data.is_a?(Hash) && data['assets'].is_a?(Array)
      data
    rescue JSON::ParserError
      nil
    end

    def count(data)
      array_of(hash_of(data)['assets']).size
    end

    def thumb_url(asset_id)
      "#{RAW_BASE}/catalog/thumbs-jpg/#{safe_id(asset_id)}.jpg"
    end

    def page_url(asset)
      u = str(hash_of(hash_of(asset)['download'])['page_url']).strip
      return u unless u.empty?
      "#{SITE_URL}/model/#{safe_id(hash_of(asset)['id'])}"
    end

    def title_ko(asset)
      str(hash_of(hash_of(asset)['titles'])['ko'], str(hash_of(asset)['id']))
    end

    def title_en(asset)
      str(hash_of(hash_of(asset)['titles'])['en'], str(hash_of(asset)['id']))
    end

    def license_id(asset)
      str(hash_of(hash_of(asset)['license'])['id'], 'CC BY 4.0')
    end

    def license_url(asset)
      str(hash_of(hash_of(asset)['license'])['url'], LICENSE_URL)
    end

    # CC BY 4.0 attribution line stored in the model and in the UI.
    def attribution(asset)
      id = safe_id(hash_of(asset)['id'])
      author = str(hash_of(asset)['author'], '최건주 (3DFreeland)')
      "\"#{title_ko(asset)}\" (#{title_en(asset)}) by #{author} / 3DFreeland — " \
        "License: #{license_id(asset)} (#{license_url(asset)}). " \
        "Source: #{page_url(asset)}"
    end

    def categories(data)
      src = hash_of(data)
      assets = array_of(src['assets'])
      counts = Hash.new(0)
      derived = {}
      assets.each do |a|
        next unless a.is_a?(Hash)
        cat = hash_of(a['category'])
        cid = str(cat['id'])
        next if cid.empty?
        counts[cid] += 1
        unless derived.key?(cid)
          derived[cid] = {
            'id' => cid,
            'ko' => str(cat['ko'], cid),
            'en' => str(cat['en'], cid),
            'count' => 0
          }
        end
      end
      raw = array_of(src['categories'])
      unless raw.empty?
        out = []
        raw.each do |item|
          next unless item.is_a?(Hash)
          d = item.dup
          cid = str(d['id'])
          d['count'] = counts[cid] > 0 ? counts[cid] : to_i(d['count'])
          out << d
        end
        return out
      end
      derived.keys.sort_by { |k| [-counts[k], k] }.map do |k|
        e = derived[k]
        e['count'] = counts[k]
        e
      end
    end

    def find_by_id(data, asset_id)
      array_of(hash_of(data)['assets']).each do |a|
        return a if a.is_a?(Hash) && str(a['id']) == str(asset_id)
      end
      nil
    end

    def github_files(asset)
      files = hash_of(hash_of(asset)['download'])['github_files']
      array_of(files).select { |f| f.is_a?(Hash) }
    end

    def release_url(asset)
      u = str(hash_of(hash_of(asset)['download'])['github_release_url']).strip
      return u unless u.empty?
      rel = hash_of(hash_of(hash_of(asset)['download'])['github_release'])
      str(rel['url'])
    end

    def find_file(asset, format)
      want = str(format).upcase
      github_files(asset).find do |f|
        str(f['format']).upcase == want && !str(f['url']).strip.empty?
      end
    end

    def file_entry(file, role)
      return nil unless file.is_a?(Hash)
      url = str(file['url']).strip
      return nil if url.empty?
      {
        'role' => role,
        'format' => str(file['format']).upcase,
        'filename' => str(file['filename'], 'download'),
        'bytes' => to_i(file['bytes']),
        'sha256' => str(file['sha256']).strip.downcase,
        'url' => url,
        'source' => str(file['source'], 'github_release')
      }
    end

    def web_glb_entry(asset)
      url = str(hash_of(hash_of(asset)['download'])['web_glb_url']).strip
      return nil if url.empty?
      sp = hash_of(asset['specs'])
      {
        'role' => 'model',
        'format' => 'GLB',
        'filename' => "#{safe_id(hash_of(asset)['id'])}.glb",
        'bytes' => to_i(sp['web_glb_bytes']),
        'sha256' => '',
        'url' => url,
        'source' => 'web_glb'
      }
    end

    # Ordered import plans for SketchUp.
    #   1. OBJ + MTL (+ TEXTURE_2K zip) — works on every desktop SketchUp, keeps textures
    #   2. DAE (if ever present in a release)
    #   3. STL — geometry only, works on every desktop SketchUp
    #   4. GLB — native SketchUp 2024.0+ (Pro/Studio); web GLB for non-release assets
    #   5. COMPLETE zip — extracted and searched for obj/dae/stl/glb as a last resort
    def import_plans(asset)
      plans = []
      return plans unless asset.is_a?(Hash)

      obj = file_entry(find_file(asset, 'OBJ'), 'model')
      if obj
        files = [obj]
        mtl = file_entry(find_file(asset, 'MTL'), 'material')
        files << mtl if mtl
        tex = file_entry(find_file(asset, 'TEXTURE_2K'), 'textures')
        if tex
          tex['optional'] = true
          files << tex
        end
        plans << { 'kind' => 'obj', 'label' => 'OBJ + MTL + 2K 텍스처', 'files' => files }
      end

      dae = file_entry(find_file(asset, 'DAE'), 'model')
      plans << { 'kind' => 'dae', 'label' => 'COLLADA (DAE)', 'files' => [dae] } if dae

      stl = file_entry(find_file(asset, 'STL'), 'model')
      plans << { 'kind' => 'stl', 'label' => 'STL (지오메트리만)', 'files' => [stl] } if stl

      glb = file_entry(find_file(asset, 'GLB'), 'model')
      if glb
        plans << { 'kind' => 'glb', 'label' => 'GLB (SketchUp 2024+)', 'files' => [glb] }
      elsif (web = web_glb_entry(asset))
        plans << { 'kind' => 'glb', 'label' => 'GLB 웹 배포본 (SketchUp 2024+)', 'files' => [web] }
      end

      complete = file_entry(find_file(asset, 'COMPLETE'), 'archive')
      if complete
        plans << { 'kind' => 'zip', 'label' => '통합 ZIP (OBJ/STL 자동 추출)', 'files' => [complete] }
      end
      plans
    end

    def format_list(asset)
      fmts = array_of(hash_of(hash_of(asset)['formats'])['list']).map(&:to_s)
      array_of(hash_of(hash_of(asset)['formats'])['extras']).each do |f|
        f = f.to_s
        fmts << f unless f.empty? || f == 'COMPLETE' || fmts.include?(f)
      end
      fmts
    end

    # UI summary (string-keyed hash, JSON-ready).
    def summary(asset)
      a = hash_of(asset)
      t = hash_of(a['titles'])
      cat = hash_of(a['category'])
      sp = hash_of(a['specs'])
      lic = hash_of(a['license'])
      dm = hash_of(sp['dimensions_m'])
      desc = hash_of(a['descriptions'])
      id = str(a['id'])
      x = to_f(dm['x'])
      y = to_f(dm['y'])
      z = to_f(dm['z'])
      dims = (x > 0 && y > 0 && z > 0) ? format('%.2f × %.2f × %.2f m', x, y, z) : '-'
      plans = import_plans(a)
      {
        'id' => id,
        'title_ko' => str(t['ko']),
        'title_en' => str(t['en']),
        'category_id' => str(cat['id']),
        'category_ko' => str(cat['ko']),
        'category_en' => str(cat['en']),
        'triangles' => to_i(sp['triangles']),
        'meshes' => to_i(sp['meshes']),
        'materials' => to_i(sp['materials']),
        'dimensions_m' => { 'x' => x, 'y' => y, 'z' => z },
        'dimensions_text' => dims,
        'texture_resolution' => str(sp['texture_resolution'], '-'),
        'texture_sets_count' => to_i(sp['texture_sets_count']),
        'formats' => format_list(a),
        'license_id' => license_id(a),
        'license_url' => license_url(a),
        'attribution' => attribution(a),
        'author' => str(a['author'], '최건주 (3DFreeland)'),
        'page_url' => page_url(a),
        'thumb_url' => thumb_url(id),
        'description_ko' => str(desc['ko']),
        'description_en' => str(desc['en']),
        'quality' => to_i(hash_of(a['quality'])['score']),
        'updated_at' => str(a['updated_at']),
        'has_release' => !github_files(a).empty?,
        'importable' => !plans.empty?,
        'import_plans' => plans.map do |p|
          {
            'kind' => p['kind'],
            'label' => p['label'],
            'formats' => p['files'].map { |f| f['format'] }.uniq
          }
        end
      }
    end

    # Keyword (Korean/English, AND across tokens) + category + sort search.
    # sort_mode: relevance | triangles_asc | triangles_desc | name | quality | newest
    def search(data, query = '', category_id = '', sort_mode = 'relevance', limit = 0)
      assets = array_of(hash_of(data)['assets'])
      q = str(query).strip.downcase
      tokens = q.split(/\s+/).map { |t| t.gsub(/\A,+/, '').gsub(/,+\z/, '') }.reject(&:empty?)
      filter = str(category_id).strip.downcase
      filter = '' if filter == 'all' || filter == '전체' || filter == '*'

      ranked = []
      assets.each do |a|
        next unless a.is_a?(Hash)
        cat = hash_of(a['category'])
        unless filter.empty?
          matched = %w[id ko en].any? { |k| str(cat[k]).downcase == filter }
          next unless matched
        end
        sp = hash_of(a['specs'])
        tri = to_i(sp['triangles'])
        t = hash_of(a['titles'])
        ko = str(t['ko'])
        en = str(t['en'])
        d = hash_of(a['descriptions'])
        tags = array_of(a['tags'])
        hay_title = [ko, en, str(a['id'])].join(' ').downcase
        hay_tags = tags.map { |v| v.to_s.downcase }.join(' ')
        hay_cat = [str(cat['id']), str(cat['ko']), str(cat['en'])].join(' ').downcase
        hay_desc = [str(d['ko']), str(d['en'])].join(' ').downcase
        score = 0
        if tokens.empty?
          score = 1
        else
          ok = true
          tokens.each do |tkn|
            if hay_title.include?(tkn) then score += 10
            elsif hay_tags.include?(tkn) then score += 6
            elsif hay_cat.include?(tkn) then score += 5
            elsif hay_desc.include?(tkn) then score += 2
            else
              ok = false
              break
            end
          end
          next unless ok
          score += 8 if hay_title.include?(q)
          score += 10 if q == ko.downcase || q == en.downcase
          score += 4 if tags.any? { |tg| tg.to_s.downcase == q }
        end
        ranked << {
          score: score,
          tri: tri,
          quality: to_i(hash_of(a['quality'])['score']),
          name: ko.empty? ? en : ko,
          updated: str(a['updated_at']),
          id: str(a['id']),
          asset: a
        }
      end

      mode = str(sort_mode, 'relevance')
      keys = case mode
             when 'triangles_asc' then [[:tri, :asc], [:score, :desc]]
             when 'triangles_desc' then [[:tri, :desc], [:score, :desc]]
             when 'name' then [[:name, :asc]]
             when 'quality' then [[:quality, :desc], [:tri, :desc]]
             when 'newest' then [[:updated, :desc], [:score, :desc]]
             else [[:score, :desc], [:quality, :desc], [:tri, :desc]]
             end
      ranked.sort! do |x, y|
        c = 0
        keys.each do |field, dir|
          begin
            c = dir == :asc ? (x[field] <=> y[field]) : (y[field] <=> x[field])
          rescue StandardError
            c = 0
          end
          break if c != 0
        end
        c == 0 ? (x[:id] <=> y[:id]) : c
      end
      out = ranked.map { |r| r[:asset] }
      lim = limit.to_i
      lim > 0 ? out.first(lim) : out
    end
  end

  # ---------------------------------------------------------------------------
  #  Cache: catalog, downloaded models, verification records
  # ---------------------------------------------------------------------------
  module Cache
    module_function

    def root
      env = ENV['DFREELAND_CACHE_DIR']
      return env if env && !env.strip.empty?
      @root ||= File.join(Dir.home, CACHE_DIR_NAME, 'cache')
    end

    def reset!
      @root = nil
    end

    def catalog_dir
      File.join(root, 'catalog')
    end

    def catalog_path
      File.join(catalog_dir, 'assets.json')
    end

    def catalog_meta_path
      File.join(catalog_dir, 'assets.meta.json')
    end

    def models_dir
      File.join(root, 'models')
    end

    def model_dir(asset_id)
      File.join(models_dir, Catalog.safe_id(asset_id))
    end

    def verify_dir
      File.join(root, 'verify')
    end

    def verify_path(asset_id)
      File.join(verify_dir, "#{Catalog.safe_id(asset_id)}.json")
    end

    def tmp_dir
      File.join(root, 'tmp')
    end

    def catalog_meta
      return {} unless File.file?(catalog_meta_path)
      parsed = JSON.parse(File.read(catalog_meta_path))
      parsed.is_a?(Hash) ? parsed : {}
    rescue StandardError
      {}
    end

    def read_catalog
      return nil unless File.file?(catalog_path)
      text = File.read(catalog_path)
      data = Catalog.parse_json(text)
      return nil unless data
      { 'data' => data, 'text' => text, 'meta' => catalog_meta }
    rescue StandardError
      nil
    end

    def save_catalog(text)
      data = Catalog.parse_json(text)
      return nil unless data
      FileUtils.mkdir_p(catalog_dir)
      tmp = "#{catalog_path}.tmp"
      File.write(tmp, text)
      File.rename(tmp, catalog_path)
      meta = {
        'api_url' => API_URL,
        'fetched_at' => Time.now.utc.iso8601,
        'count' => Catalog.count(data),
        'addon_version' => ADDON_VERSION
      }
      File.write(catalog_meta_path, JSON.generate(meta))
      meta
      { 'data' => data, 'text' => text, 'meta' => meta }
    end

    def read_verify(asset_id)
      path = verify_path(asset_id)
      return {} unless File.file?(path)
      parsed = JSON.parse(File.read(path))
      parsed.is_a?(Hash) ? parsed : {}
    rescue StandardError
      {}
    end

    def write_verify(asset_id, record)
      FileUtils.mkdir_p(verify_dir)
      File.write(verify_path(asset_id), JSON.generate(record))
    end

    def update_verify(asset_id, key, value)
      rec = read_verify(asset_id)
      rec[key] = value
      write_verify(asset_id, rec)
      rec
    end

    def clear!
      %w[catalog verify tmp].each do |sub|
        dir = File.join(root, sub)
        FileUtils.rm_rf(dir) if File.directory?(dir)
      end
    end
  end

  # ---------------------------------------------------------------------------
  #  Http: synchronous Net::HTTP helper (catalog refresh fallback, tests, CLIs)
  # ---------------------------------------------------------------------------
  module Http
    module_function

    # Returns { 'ok' => bool, 'code' => Integer, 'body' => String, 'error' => String }
    def get(url, headers: {}, timeout: 90, redirects: 5)
      if redirects < 0
        return { 'ok' => false, 'code' => 0, 'body' => nil, 'error' => '리다이렉트 횟수 초과' }
      end
      uri = begin
        URI.parse(url.to_s)
      rescue URI::InvalidURIError
        nil
      end
      unless uri.is_a?(URI::HTTP) && !uri.host.nil?
        return { 'ok' => false, 'code' => 0, 'body' => nil, 'error' => "지원하지 않는 URL: #{url}" }
      end
      req_headers = { 'User-Agent' => USER_AGENT, 'Accept' => '*/*' }.merge(headers)
      res = nil
      Net::HTTP.start(uri.host, uri.port, use_ssl: uri.scheme == 'https',
                      open_timeout: 20, read_timeout: timeout) do |http|
        req = Net::HTTP::Get.new(uri.request_uri, req_headers)
        res = http.request(req)
      end
      code = res.code.to_i
      if code >= 300 && code < 400 && res['location']
        nxt = URI.join(uri.to_s, res['location']).to_s
        return get(nxt, headers: headers, timeout: timeout, redirects: redirects - 1)
      end
      if code >= 200 && code < 300
        { 'ok' => true, 'code' => code, 'body' => res.body, 'error' => '' }
      else
        { 'ok' => false, 'code' => code, 'body' => nil, 'error' => "HTTP #{code}" }
      end
    rescue StandardError => e
      { 'ok' => false, 'code' => 0, 'body' => nil, 'error' => "#{e.class}: #{e.message}" }
    end

    def get_bytes(url, headers: {}, timeout: 90)
      res = get(url, headers: headers, timeout: timeout)
      return res if res['ok']
      res.merge('body' => nil)
    end
  end

  # ---------------------------------------------------------------------------
  #  Downloader: verify (byte size + SHA-256) and store files in the cache
  # ---------------------------------------------------------------------------
  module Downloader
    module_function

    def sha256_file(path)
      Digest::SHA256.file(path).hexdigest
    end

    # Verify a file against the catalog entry.
    # Returns [ok, message, actual_sha256]
    def verify_file(path, expected_bytes = 0, expected_sha256 = '')
      return [false, '파일이 없습니다', ''] unless File.file?(path)
      size = File.size(path)
      return [false, '빈 파일입니다', ''] if size <= 0
      eb = expected_bytes.to_i
      if eb > 0 && size != eb
        return [false, "크기 불일치: 받은 #{size} B, 카탈로그 #{eb} B", '']
      end
      actual = sha256_file(path)
      sha = expected_sha256.to_s.strip.downcase
      if !sha.empty? && actual != sha
        return [false, "SHA-256 불일치: 받은 #{actual[0, 12]}…, 카탈로그 #{sha[0, 12]}…", actual]
      end
      [true, '', actual]
    end

    def safe_filename(name)
      base = File.basename(name.to_s)
      base = base.gsub(/[^A-Za-z0-9._\-]+/, '_')
      base = 'download' if base.empty? || base == '.' || base == '..'
      base
    end

    # Destination path inside the asset's model folder.
    def dest_path(asset_id, filename)
      dir = Cache.model_dir(asset_id)
      FileUtils.mkdir_p(dir)
      File.join(dir, safe_filename(filename))
    end

    def entry_key(entry, filename)
      "#{entry['format'].to_s.upcase}:#{filename}"
    end

    def expected_sha_for(entry, asset_id, filename)
      sha = entry['sha256'].to_s.strip.downcase
      return sha unless sha.empty?
      if entry['source'] == 'web_glb'
        rec = Cache.read_verify(asset_id)[entry_key(entry, filename)]
        return rec['sha256'].to_s if rec.is_a?(Hash)
      end
      ''
    end

    def entry_filename(entry, asset_id)
      format = entry['format'].to_s.upcase
      fname = safe_filename(entry['filename'])
      fname = "#{Catalog.safe_id(asset_id)}.#{format.downcase}" if fname == 'download'
      fname
    end

    # Reuse an already downloaded + verified file. Returns [ok, path, sha256].
    def cached_entry(entry, asset_id)
      fname = entry_filename(entry, asset_id)
      dest = File.join(Cache.model_dir(asset_id), fname)
      return [false, nil, ''] unless File.file?(dest)
      expected_sha = expected_sha_for(entry, asset_id, fname)
      ok, _msg, actual = verify_file(dest, entry['bytes'], expected_sha)
      ok ? [true, dest, actual] : [false, nil, '']
    end

    # Verify downloaded bytes and store them as <cache>/models/<id>/<filename>.
    # Returns [ok, path, sha256, error].
    def store_entry(entry, asset_id, body)
      fname = entry_filename(entry, asset_id)
      dest = dest_path(asset_id, fname)
      expected_bytes = entry['bytes'].to_i
      expected_sha = expected_sha_for(entry, asset_id, fname)
      if body.nil?
        return [false, nil, '', "다운로드 본문이 비어 있습니다 (#{fname})"]
      end
      body = body.b if body.respond_to?(:b)
      if expected_bytes > 0 && body.bytesize != expected_bytes
        return [false, nil, '', "크기 불일치: 받은 #{body.bytesize} B, 카탈로그 #{expected_bytes} B (#{fname})"]
      end
      FileUtils.mkdir_p(Cache.tmp_dir)
      tmp = File.join(Cache.tmp_dir, "#{Catalog.safe_id(asset_id)}_#{fname}.part")
      File.open(tmp, 'wb') { |f| f.write(body) }
      ok, msg, actual = verify_file(tmp, expected_bytes, expected_sha)
      unless ok
        FileUtils.rm_f(tmp)
        return [false, nil, '', "#{msg} (#{fname})"]
      end
      FileUtils.mv(tmp, dest)
      if entry['source'] == 'web_glb' && expected_sha.empty?
        Cache.update_verify(asset_id, entry_key(entry, fname), {
          'sha256' => actual, 'bytes' => File.size(dest), 'url' => entry['url'],
          'source' => 'web_glb', 'verified_at' => Time.now.utc.iso8601
        })
      end
      [true, dest, actual, '']
    end

    # Synchronous conveniences (used by tests and CLIs).
    # Returns [ok, path, sha256, error].
    def fetch_entry(entry, asset_id, http_get: nil)
      ok, path, sha = cached_entry(entry, asset_id)
      return [true, path, sha, ''] if ok
      getter = http_get || ->(url) { Http.get_bytes(url, timeout: 300) }
      res = getter.call(entry['url'])
      unless res && res['ok']
        filename = entry_filename(entry, asset_id)
        return [false, nil, '', "다운로드 실패 (#{filename}): #{res ? res['error'] : '응답 없음'}"]
      end
      store_entry(entry, asset_id, res['body'])
    end
  end
end
