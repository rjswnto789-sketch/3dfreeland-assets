# frozen_string_literal: true
#
# 3DFreeland Free 3D Assets — download, verify, unzip and SketchUp import.
#
# The transfer layer is a "transport" object with one method:
#
#   transport.get(url, headers) { |res| ... }   # res = {'ok','code','body','error'}
#
# * SketchupTransport (main.rb) uses Sketchup::Http::Request (async, SketchUp 2017+)
# * SyncTransport (below) uses Net::HTTP and is used by the unit tests / CLI
#
# Everything else (planning, verification, ZIP extraction, placement transform,
# attribute dictionary) is plain Ruby and unit-tested outside SketchUp.

require 'zlib'
require 'fileutils'
require 'time'
require File.join(File.dirname(__FILE__), 'api_client')

module DFreelandAssets
  class ImportError < StandardError; end

  # ---------------------------------------------------------------------------
  #  Minimal ZIP reader (stored + deflate, central directory, path traversal safe)
  # ---------------------------------------------------------------------------
  module ZipReader
    class ZipError < StandardError; end

    EOCD_SIG = 0x06054b50
    CEN_SIG  = 0x02014b50
    LOC_SIG  = 0x04034b50

    module_function

    def find_eocd(data)
      return nil if data.bytesize < 22
      sig = [EOCD_SIG].pack('V')
      lowest = [data.bytesize - 22 - 65_535, 0].max
      pos = data.bytesize - 22
      while pos >= lowest
        idx = data.rindex(sig, pos)
        break if idx.nil? || idx < lowest
        clen = data[idx + 20, 2].to_s.unpack1('v')
        return idx if idx + 22 + clen.to_i <= data.bytesize
        pos = idx - 1
      end
      nil
    end

    def entries(zip_path)
      data = File.binread(zip_path)
      eocd = find_eocd(data)
      raise ZipError, 'ZIP 형식이 아닙니다 (EOCD를 찾을 수 없음)' unless eocd
      _sig, _disk, _cd_disk, _n_disk, total, _cd_size, cd_offset, _clen = data[eocd, 22].unpack('VvvvvVVv')
      if total == 0xFFFF || cd_offset == 0xFFFFFFFF
        raise ZipError, 'ZIP64 아카이브는 지원하지 않습니다'
      end
      list = []
      pos = cd_offset
      total.times do
        header = data[pos, 46]
        raise ZipError, 'ZIP 중앙 디렉터리가 손상되었습니다' unless header && header.bytesize == 46
        sig, _vm, _vn, flags, method, _mt, _md, _crc, comp_size, uncomp_size, name_len, extra_len, comment_len,
          _disk_start, _int_attr, _ext_attr, local_offset = header.unpack('VvvvvvvVVVvvvvvVV')
        raise ZipError, 'ZIP 중앙 디렉터리 서명 오류' unless sig == CEN_SIG
        name = data[pos + 46, name_len].to_s.dup.force_encoding('UTF-8')
        name = name.scrub('?')
        list << {
          name: name,
          flags: flags,
          method: method,
          comp_size: comp_size,
          uncomp_size: uncomp_size,
          local_offset: local_offset
        }
        pos += 46 + name_len + extra_len + comment_len
      end
      list
    end

    # Returns a safe relative path (or nil for unsafe/absolute/traversal names).
    def safe_relative(name)
      n = name.to_s.tr('\\', '/')
      return nil if n.start_with?('/') || n =~ /\A[A-Za-z]:\//
      n = n.sub(%r{\A(\./)+}, '')
      parts = n.split('/').reject { |p| p.empty? || p == '.' }
      return nil if parts.empty? || parts.any? { |p| p == '..' }
      parts.join('/')
    end

    # Extract every file entry into dest_dir. Returns [ok, extracted_rel_paths, error].
    def extract(zip_path, dest_dir)
      data = File.binread(zip_path)
      extracted = []
      entries(zip_path).each do |e|
        raw_name = e[:name]
        next if raw_name.end_with?('/') || raw_name.tr('\\', '/').start_with?('__MACOSX/')
        rel = safe_relative(raw_name)
        next if rel.nil?
        lh = data[e[:local_offset], 30]
        raise ZipError, "로컬 파일 헤더가 손상되었습니다: #{raw_name}" unless lh && lh.bytesize == 30
        sig, _ver, _flags, _method, _mt, _md, _crc, _cs, _us, nlen, elen = lh.unpack('VvvvvvVVVvv')
        raise ZipError, "로컬 파일 헤더 서명 오류: #{raw_name}" unless sig == LOC_SIG
        start = e[:local_offset] + 30 + nlen + elen
        compressed = data[start, e[:comp_size]].to_s
        content = case e[:method]
                  when 0
                    compressed
                  when 8
                    zstream = Zlib::Inflate.new(-Zlib::MAX_WBITS)
                    begin
                      out = zstream.inflate(compressed)
                      zstream.finish
                      out
                    ensure
                      zstream.close
                    end
                  else
                    raise ZipError, "지원하지 않는 ZIP 압축 방식(#{e[:method]}): #{raw_name}"
                  end
        full = File.join(dest_dir, rel)
        FileUtils.mkdir_p(File.dirname(full))
        File.open(full, 'wb') { |f| f.write(content) }
        extracted << rel
      end
      [true, extracted, '']
    rescue ZipError, Zlib::Error, StandardError => e
      [false, extracted || [], "ZIP 압축 해제 실패: #{e.message}"]
    end
  end

  # ---------------------------------------------------------------------------
  #  SyncTransport — Net::HTTP; used in tests / CLI. Calls the block inline.
  # ---------------------------------------------------------------------------
  class SyncTransport
    def initialize(timeout: 300)
      @timeout = timeout
      @requests = []
    end

    def get(url, headers = {}, &callback)
      res = Http.get_bytes(url, headers: headers, timeout: @timeout)
      @requests << res
      callback.call(res)
      res
    end
  end

  # ---------------------------------------------------------------------------
  #  Importer: pure SketchUp-side import + placement + attributes
  # ---------------------------------------------------------------------------
  module Importer
    ATTRIBUTE_DICT = '3DFreeland'
    MODEL_EXTENSIONS = %w[.obj .dae .stl .glb .gltf].freeze

    module_function

    # Translation that puts the bounding box bottom at z=0 and its XY center at
    # the origin. min_xyz/max_xyz are [x, y, z] in SketchUp internal units.
    def placement_translation(min_xyz, max_xyz)
      cx = (min_xyz[0].to_f + max_xyz[0].to_f) / 2.0
      cy = (min_xyz[1].to_f + max_xyz[1].to_f) / 2.0
      [-cx, -cy, -min_xyz[2].to_f]
    end

    # Sketchup::Model#import options per format.
    def import_options(format)
      opts = { :show_summary => false, :preserve_origin => false }
      case format.to_s.upcase
      when 'OBJ'
        opts[:options] = {
          :units => 'Meters',
          :swap_yz => true, # Blender OBJ is Y-up; SketchUp is Z-up
          :merge_coplanar_faces => true,
          :triangulated_faces => true,
          :double_sided_faces => false,
          :edges => false,
          :texture_maps => true
        }
      when 'DAE'
        opts[:options] = {
          :units => 'Meters',
          :swap_yz => true,
          :merge_coplanar_faces => true,
          :triangulated_faces => true,
          :texture_maps => true
        }
      when 'STL'
        opts[:options] = {
          :units => 'Meters',
          :swap_yz => true,
          :merge_coplanar_faces => true
        }
      when 'GLB', 'GLTF'
        # Native glTF/GLB import (SketchUp 2024.0+, Pro/Studio). No extra options.
        opts = { :show_summary => false }
      end
      opts
    end

    def attribute_values(asset, format, file_path, sha256: '', source_url: '')
      {
        'df_asset_id' => Catalog.str(hash_of_key(asset, 'id')),
        'df_title' => "#{Catalog.title_ko(asset)} / #{Catalog.title_en(asset)}",
        'df_license' => Catalog.license_id(asset),
        'df_license_url' => Catalog.license_url(asset),
        'df_attribution' => Catalog.attribution(asset),
        'df_source_url' => Catalog.page_url(asset),
        'df_author' => Catalog.str(hash_of_key(asset, 'author'), '최건주 (3DFreeland)'),
        'df_format' => format.to_s.upcase,
        'df_file' => File.basename(file_path.to_s),
        'df_import_sha256' => sha256.to_s,
        'df_import_url' => source_url.to_s,
        'df_plugin_version' => ADDON_VERSION,
        'df_imported_at' => Time.now.utc.iso8601
      }
    end

    def hash_of_key(asset, key)
      asset.is_a?(Hash) ? asset[key] : nil
    end

    # Import `path` into the active model via model.import, wrap it in a named
    # group, move its bounding box to XY-center origin / bottom z=0, record the
    # 3DFreeland attribute dictionary, select it and zoom to it.
    def import_model_file(model, path, format, asset, sha256: '', source_url: '')
      fmt = format.to_s.upcase
      raise ImportError, "파일이 없습니다: #{path}" unless File.file?(path)
      before = model.entities.to_a
      result = model.import(path, import_options(fmt))
      raise ImportError, "SketchUp이 #{fmt} 파일을 임포트하지 못했습니다 (false 반환)" unless result
      fresh = model.entities.to_a - before
      raise ImportError, '임포트된 지오메트리가 없습니다' if fresh.empty?

      bbox = Geom::BoundingBox.new
      fresh.each do |ent|
        next unless ent.respond_to?(:bounds)
        bbox.add(ent.bounds)
      end
      raise ImportError, '임포트된 지오메트리의 경계 상자를 계산할 수 없습니다' if bbox.empty?

      min = [bbox.min.x.to_f, bbox.min.y.to_f, bbox.min.z.to_f]
      max = [bbox.max.x.to_f, bbox.max.y.to_f, bbox.max.z.to_f]
      tr = placement_translation(min, max)
      attrs = attribute_values(asset, fmt, path, sha256: sha256, source_url: source_url)
      title = Catalog.title_ko(asset)

      model.start_operation('3DFreeland 에셋 임포트', true)
      begin
        container = model.entities.add_group(fresh)
        container.name = "3DFreeland — #{title}"
        translation = Geom::Transformation.translation(Geom::Vector3d.new(tr[0], tr[1], tr[2]))
        container.transform!(translation)
        attrs.each { |k, v| container.set_attribute(ATTRIBUTE_DICT, k, v) }
        begin
          definition = container.respond_to?(:definition) ? container.definition : nil
          if definition
            definition.set_attribute(ATTRIBUTE_DICT, 'df_asset_id', attrs['df_asset_id'])
            definition.set_attribute(ATTRIBUTE_DICT, 'df_license', attrs['df_license'])
            definition.set_attribute(ATTRIBUTE_DICT, 'df_attribution', attrs['df_attribution'])
          end
        rescue StandardError
          # Group definitions may be read-only in some older versions — the
          # instance attributes above are the source of truth.
        end
        model.selection.clear
        model.selection.add(container)
        model.commit_operation
      rescue StandardError
        model.abort_operation
        raise
      end

      view = model.respond_to?(:active_view) ? model.active_view : nil
      begin
        view.zoom(container) if view && view.respond_to?(:zoom)
      rescue StandardError
      end

      to_m = 0.0254 # SketchUp internal length unit (inch) → metres
      {
        'ok' => true,
        'asset_id' => attrs['df_asset_id'],
        'format' => fmt,
        'file' => File.basename(path),
        'sha256' => sha256.to_s,
        'bytes' => File.size(path),
        'entity_name' => container.name,
        'translation' => tr,
        'bounds_min' => min,
        'bounds_max' => max,
        'size_m' => [
          ((max[0] - min[0]) * to_m).round(3),
          ((max[1] - min[1]) * to_m).round(3),
          ((max[2] - min[2]) * to_m).round(3)
        ],
        'attributes' => attrs
      }
    end

    # Finds an importable 3D file inside a list of extracted relative paths.
    # Preference: OBJ → DAE → STL → GLB/GLTF.
    def pick_extracted_model(rel_paths)
      %w[.obj .dae .stl .glb .gltf].each do |ext|
        hit = rel_paths.select { |p| File.extname(p).downcase == ext }
                       .min_by { |p| [p.count('/'), p.length] }
        return [ext, hit] if hit
      end
      [nil, nil]
    end
  end

  # ---------------------------------------------------------------------------
  #  AssetImporter: callback-driven pipeline (plans → download/verify → import)
  # ---------------------------------------------------------------------------
  class AssetImporter
    attr_reader :result

    def initialize(model:, transport: nil, progress: nil, defer: nil)
      @model = model
      @transport = transport || SyncTransport.new
      @progress = progress || ->(_payload) {}
      @defer = defer || ->(&blk) { blk.call }
      @result = nil
    end

    # Starts the import. `on_done.call(result_hash)` fires once at the end.
    # With SyncTransport the whole flow completes before #start returns and
    # @result holds the outcome.
    def start(asset, &on_done)
      @asset = asset
      @on_done = on_done
      @asset_id = Catalog.str(asset.is_a?(Hash) ? asset['id'] : nil)
      @plans = Catalog.import_plans(asset)
      @tried = []
      @result = nil
      @cancelled = false
      if @plans.empty?
        finish('ok' => false, 'asset_id' => @asset_id,
               'error' => '이 에셋에는 SketchUp에서 임포트할 수 있는 파일(OBJ/STL/GLB/ZIP)이 없습니다')
        return
      end
      @plan_index = 0
      run_plan(@plans[0])
    end

    # Requests cancellation; the pipeline stops at the next checkpoint.
    def cancel
      @cancelled = true
      finish('ok' => false, 'asset_id' => @asset_id, 'cancelled' => true, 'error' => '사용자가 임포트를 취소했습니다')
    end

    private

    def cancelled?
      @cancelled == true
    end

    def plan_label(plan)
      "#{plan['label']} [#{plan['files'].map { |f| f['format'] }.join('+')}]"
    end

    def run_plan(plan)
      @plan = plan
      @file_index = 0
      @fetched = []
      @warnings = []
      next_file
    end

    def next_file
      return if cancelled?
      files = @plan['files']
      if @file_index >= files.size
        after_files
        return
      end
      entry = files[@file_index]
      @progress.call({
        'phase' => 'check', 'asset_id' => @asset_id, 'plan' => @plan['kind'],
        'file' => entry['filename'], 'bytes' => entry['bytes']
      })
      ok, path, sha = Downloader.cached_entry(entry, @asset_id)
      if ok
        @progress.call({
          'phase' => 'cached', 'asset_id' => @asset_id, 'file' => File.basename(path),
          'bytes' => File.size(path), 'sha256' => sha
        })
        @fetched << { 'entry' => entry, 'path' => path, 'sha256' => sha }
        @file_index += 1
        @defer.call { next_file }
        return
      end
      @progress.call({
        'phase' => 'download', 'asset_id' => @asset_id, 'plan' => @plan['kind'],
        'file' => entry['filename'], 'bytes' => entry['bytes']
      })
      @transport.get(entry['url']) do |res|
        handle_response(entry, res)
      end
    end

    def handle_response(entry, res)
      return if cancelled?
      ok = false
      error = ''
      if res && res['ok'] && !res['body'].nil?
        ok, path, sha, error = Downloader.store_entry(entry, @asset_id, res['body'])
      else
        error = "다운로드 실패: #{res ? res['error'] : '응답 없음'}"
      end
      if ok
        @progress.call({
          'phase' => 'verified', 'asset_id' => @asset_id, 'file' => File.basename(path),
          'bytes' => File.size(path), 'sha256' => sha
        })
        @fetched << { 'entry' => entry, 'path' => path, 'sha256' => sha }
        @file_index += 1
        @defer.call { next_file }
      elsif entry['optional']
        @warnings << "#{entry['filename']}: #{error}"
        @progress.call({ 'phase' => 'warning', 'asset_id' => @asset_id, 'message' => "#{entry['filename']} 건너뜀 — #{error}" })
        @file_index += 1
        @defer.call { next_file }
      else
        plan_failed("#{error} (#{entry['filename']})")
      end
    end

    def fetched_by_role(role)
      @fetched.find { |f| f['entry']['role'] == role }
    end

    def after_files
      return if cancelled?
      case @plan['kind']
      when 'obj'
        model_file = fetched_by_role('model')
        return plan_failed('OBJ 파일이 준비되지 않았습니다') unless model_file
        dir = File.dirname(model_file['path'])
        tex = fetched_by_role('textures')
        if tex
          ok, files, error = ZipReader.extract(tex['path'], dir)
          if ok
            @progress.call({ 'phase' => 'extract', 'asset_id' => @asset_id, 'count' => files.size, 'target' => 'TEXTURE_2K' })
          else
            @warnings << "텍스처 압축 해제 실패: #{error}"
          end
        end
        prepare_import('OBJ', model_file['path'], model_file['sha256'], model_file['entry']['url'])
      when 'dae', 'stl', 'glb'
        model_file = fetched_by_role('model')
        return plan_failed("#{@plan['kind'].upcase} 파일이 준비되지 않았습니다") unless model_file
        prepare_import(@plan['kind'].upcase, model_file['path'], model_file['sha256'], model_file['entry']['url'])
      when 'zip'
        archive = fetched_by_role('archive')
        return plan_failed('ZIP 파일이 준비되지 않았습니다') unless archive
        dest = File.join(Cache.model_dir(@asset_id), 'complete')
        ok, files, error = ZipReader.extract(archive['path'], dest)
        return plan_failed(error) unless ok
        ext, rel = Importer.pick_extracted_model(files)
        unless rel
          return plan_failed('ZIP 안에 임포트 가능한 3D 파일(.obj/.dae/.stl/.glb)이 없습니다')
        end
        fmt = ext.delete('.').upcase
        prepare_import(fmt, File.join(dest, rel), archive['sha256'],
                       archive['entry']['url'], 'archive' => File.basename(archive['path']))
      else
        plan_failed("알 수 없는 임포트 방식: #{@plan['kind']}")
      end
    end

    def prepare_import(format, path, sha, url, extra = {})
      return if cancelled?
      @progress.call({
        'phase' => 'import', 'asset_id' => @asset_id, 'format' => format,
        'file' => File.basename(path), 'plan' => @plan['kind']
      })
      @defer.call { perform_import(format, path, sha, url, extra) }
    end

    def perform_import(format, path, sha, url, _extra = {})
      return if cancelled?
      res = Importer.import_model_file(@model, path, format, @asset, sha256: sha, source_url: url)
      payload = res.merge(
        'plan' => @plan['kind'],
        'plan_label' => plan_label(@plan),
        'warnings' => @warnings,
        'tried' => @tried
      )
      finish(payload)
    rescue StandardError => e
      msg = e.message.to_s
      if format == 'GLB'
        msg += ' — GLB 직접 임포트는 SketchUp 2024.0 이상(Pro/Studio)에서 지원됩니다.'
      end
      plan_failed(msg)
    end

    def plan_failed(message)
      @tried << { 'kind' => @plan['kind'], 'label' => @plan['label'], 'error' => message }
      @plan_index += 1
      if @plan_index < @plans.size
        nxt = @plans[@plan_index]
        @progress.call({
          'phase' => 'fallback', 'asset_id' => @asset_id,
          'from' => plan_label(@plan), 'to' => plan_label(nxt), 'reason' => message
        })
        run_plan(nxt)
      else
        hints = []
        just_zip = @tried.all? { |t| t['kind'] == 'glb' }
        if just_zip
          hints << '이 에셋은 웹 GLB만 제공됩니다. SketchUp 2024.0 이상 Pro/Studio에서는 GLB를 바로 임포트할 수 있고, ' \
                   '이전 버전에서는 에셋 페이지에서 받아 Blender 등에서 OBJ/STL로 변환해 주세요.'
        end
        detail = @tried.map { |t| "#{t['label']}: #{t['error']}" }.join(' / ')
        finish('ok' => false, 'asset_id' => @asset_id,
               'error' => "임포트 실패 — #{detail}", 'hint' => hints.join(' '),
               'tried' => @tried, 'page_url' => Catalog.page_url(@asset),
               'warnings' => @warnings)
      end
    end

    def finish(result)
      return result if @result
      @result = result
      @progress.call({ 'phase' => result['ok'] ? 'done' : 'error', 'asset_id' => @asset_id, 'result' => result })
      @on_done&.call(result)
      result
    end
  end
end
