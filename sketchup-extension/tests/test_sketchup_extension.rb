# frozen_string_literal: true
#
# Unit tests for the 3DFreeland SketchUp extension (pure Ruby, no SketchUp).
#
#   /path/to/ruby sketchup-extension/tests/test_sketchup_extension.rb
#
# Uses the real api/v1/assets.json catalog, a local 127.0.0.1 HTTP fixture
# server, and a fake SketchUp model (Geom::BoundingBox/Transformation etc.).

require 'minitest/autorun'
require 'json'
require 'digest'
require 'zlib'
require 'fileutils'
require 'tmpdir'
require 'socket'
require 'net/http'

HERE = File.dirname(File.expand_path(__FILE__))
EXT_DIR = File.expand_path('..', HERE)
REPO_DIR = File.expand_path('..', EXT_DIR)

$LOAD_PATH.unshift(File.join(EXT_DIR, 'dfreeland_assets'))
require 'api_client'
require 'importer'

# -----------------------------------------------------------------------------
#  Fake SketchUp geometry / model
# -----------------------------------------------------------------------------
module Geom
  class Vector3d
    attr_reader :x, :y, :z

    def initialize(x, y, z)
      @x = x
      @y = y
      @z = z
    end
  end

  class Point3d
    attr_reader :x, :y, :z

    def initialize(x, y, z)
      @x = x
      @y = y
      @z = z
    end
  end

  class Transformation
    attr_reader :translation_vector

    def self.translation(vector)
      tr = new
      tr.instance_variable_set(:@translation_vector, vector)
      tr
    end
  end

  class BoundingBox
    attr_reader :min, :max

    def initialize
      @min = nil
      @max = nil
    end

    def empty?
      @min.nil?
    end

    def add(obj)
      if obj.is_a?(BoundingBox)
        add_points([[obj.min.x, obj.min.y, obj.min.z], [obj.max.x, obj.max.y, obj.max.z]]) unless obj.empty?
      elsif obj.respond_to?(:x)
        add_points([[obj.x, obj.y, obj.z]])
      end
      self
    end

    def add_points(points)
      points.each do |p|
        if @min.nil?
          @min = Point3d.new(p[0].to_f, p[1].to_f, p[2].to_f)
          @max = Point3d.new(p[0].to_f, p[1].to_f, p[2].to_f)
        else
          @min = Point3d.new([@min.x, p[0].to_f].min, [@min.y, p[1].to_f].min, [@min.z, p[2].to_f].min)
          @max = Point3d.new([@max.x, p[0].to_f].max, [@max.y, p[1].to_f].max, [@max.z, p[2].to_f].max)
        end
      end
      self
    end
  end
end

class FakeDefinition
  attr_reader :attrs

  def initialize
    @attrs = {}
  end

  def set_attribute(dict, key, value)
    @attrs[dict] ||= {}
    @attrs[dict][key] = value
  end
end

class FakeEntity
  attr_reader :min, :max, :attrs, :name, :transformations
  attr_accessor :tag

  def initialize(min:, max:, tag: nil)
    @min = min.map(&:to_f)
    @max = max.map(&:to_f)
    @tag = tag
    @attrs = {}
    @transformations = []
    @name = ''
  end

  def bounds
    bb = Geom::BoundingBox.new
    bb.add_points([@min, @max])
    bb
  end

  def set_attribute(dict, key, value)
    @attrs[dict] ||= {}
    @attrs[dict][key] = value
  end

  def attribute_dictionary(dict)
    @attrs[dict] ||= {}
  end

  def name=(value)
    @name = value
  end

  def transform!(tr)
    v = tr.translation_vector
    @min = [@min[0] + v.x, @min[1] + v.y, @min[2] + v.z]
    @max = [@max[0] + v.x, @max[1] + v.y, @max[2] + v.z]
    @transformations << [v.x, v.y, v.z]
  end
end

class FakeGroup < FakeEntity
  attr_reader :entities, :definition

  def initialize(fresh)
    union_min = [0, 1, 2].map { |i| fresh.map { |e| e.min[i] }.min }
    union_max = [0, 1, 2].map { |i| fresh.map { |e| e.max[i] }.max }
    super(min: union_min, max: union_max)
    @entities = fresh.dup
    @definition = FakeDefinition.new
  end
end

class FakeEntities
  def initialize
    @list = []
  end

  def to_a
    @list.dup
  end

  def <<(entity)
    @list << entity
    entity
  end

  def add_group(entities)
    entities = [entities] unless entities.is_a?(Array)
    @list -= entities
    group = FakeGroup.new(entities)
    @list << group
    group
  end
end

class FakeSelection
  attr_reader :items

  def initialize
    @items = []
  end

  def clear
    @items.clear
  end

  def add(entity)
    @items << entity
  end
end

class FakeView
  attr_reader :zoomed

  def zoom(entity)
    @zoomed = entity
  end
end

class FakeModel
  attr_reader :entities, :selection, :active_view, :import_calls, :operations
  attr_accessor :glb_ok, :fail_import

  def initialize(glb_ok: false)
    @entities = FakeEntities.new
    @selection = FakeSelection.new
    @active_view = FakeView.new
    @import_calls = []
    @operations = []
    @glb_ok = glb_ok
    @fail_import = false
    @import_count = 0
  end

  def import(path, opts)
    @import_calls << { path: path, opts: opts }
    return false if @fail_import
    ext = File.extname(path).downcase
    return false if ext == '.glb' && !@glb_ok
    @import_count += 1
    case ext
    when '.obj'
      @entities << FakeEntity.new(min: [-1, -2, 3], max: [2, 4, 9], tag: :obj_a)
      @entities << FakeEntity.new(min: [2, -2, 3], max: [5, 4, 9], tag: :obj_b)
    when '.stl'
      @entities << FakeEntity.new(min: [0, 0, 0], max: [1, 1, 1], tag: :stl)
    when '.glb'
      @entities << FakeEntity.new(min: [10, 20, 30], max: [12, 22, 34], tag: :glb)
    else
      return false
    end
    true
  end

  def start_operation(name, _flag = false)
    @operations << [:start, name]
  end

  def commit_operation
    @operations << [:commit]
  end

  def abort_operation
    @operations << [:abort]
  end
end

# -----------------------------------------------------------------------------
#  Local HTTP fixture server
# -----------------------------------------------------------------------------
class TinyHttpServer
  attr_reader :hits

  def initialize(routes)
    @routes = routes
    @hits = Hash.new(0)
    @server = TCPServer.new('127.0.0.1', 0)
    @port = @server.addr[1]
    @thread = Thread.new do
      loop do
        begin
          sock = @server.accept
          handle(sock)
        rescue IOError, Errno::EBADF
          break
        end
      end
    end
  end

  def url(path)
    "http://127.0.0.1:#{@port}#{path}"
  end

  def handle(sock)
    line = sock.gets
    return sock.close if line.nil?
    method, path, = line.split(' ')
    while (h = sock.gets) && h.strip != ''
    end
    @hits[path] += 1
    route = @routes[path]
    route = route.call if route.respond_to?(:call)
    if route.nil?
      sock.write("HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
    elsif route.is_a?(Array) && route[0] == :redirect
      sock.write("HTTP/1.1 302 Found\r\nLocation: #{route[1]}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
    else
      body = route
      sock.write("HTTP/1.1 200 OK\r\nContent-Type: application/octet-stream\r\n" \
                 "Content-Length: #{body.bytesize}\r\nConnection: close\r\n\r\n")
      sock.write(body) unless method == 'HEAD'
    end
    sock.close
  rescue StandardError
    begin
      sock.close
    rescue StandardError
      nil
    end
  end

  def stop
    @server.close
  rescue StandardError
    nil
  ensure
    @thread&.kill
  end
end

class TestTransport
  attr_reader :calls

  def initialize
    @calls = []
  end

  def get(url, _headers = {}, &callback)
    @calls << url
    res = DFreelandAssets::Http.get_bytes(url, timeout: 15)
    callback.call(res) if callback
    res
  end
end

# -----------------------------------------------------------------------------
#  Helpers
# -----------------------------------------------------------------------------
def build_zip(entries, method: 8)
  local = ''.b
  central = ''.b
  entries.each do |name, content|
    name_b = name.b
    content_b = content.b
    crc = Zlib.crc32(content_b)
    comp = if method == 8
             z = Zlib::Deflate.new(Zlib::DEFAULT_COMPRESSION, -Zlib::MAX_WBITS)
             c = z.deflate(content_b, Zlib::FINISH)
             z.close
             c
           else
             content_b
           end
    offset = local.bytesize
    local << [0x04034b50, 20, 0, method, 0, 0, crc, comp.bytesize, content_b.bytesize, name_b.bytesize, 0].pack('VvvvvvVVVvv')
    local << name_b << comp
    central << [0x02014b50, 20, 20, 0, method, 0, 0, crc, comp.bytesize, content_b.bytesize,
                name_b.bytesize, 0, 0, 0, 0, 0, offset].pack('VvvvvvvVVVvvvvvVV')
    central << name_b
  end
  eocd = [0x06054b50, 0, 0, entries.size, entries.size, central.bytesize, local.bytesize, 0].pack('VvvvvVVv')
  local + central + eocd
end

def deep_copy(obj)
  Marshal.load(Marshal.dump(obj))
end

def catalog_file(spec, server)
  {
    'format' => spec[:format],
    'filename' => spec[:filename],
    'bytes' => spec[:bytes].bytesize,
    'sha256' => spec[:sha_override] || Digest::SHA256.hexdigest(spec[:bytes]),
    'url' => server.url(spec[:path])
  }
end

# -----------------------------------------------------------------------------
#  Tests
# -----------------------------------------------------------------------------
class CatalogTest < Minitest::Test
  CATALOG_PATH = File.join(REPO_DIR, 'api', 'v1', 'assets.json')

  def setup
    @data = DFreelandAssets::Catalog.parse_json(File.read(CATALOG_PATH))
    refute_nil @data, 'api/v1/assets.json must parse'
  end

  def test_real_catalog_counts
    assert_operator DFreelandAssets::Catalog.count(@data), :>=, 284
    ids = @data['assets'].map { |a| a['id'] }
    assert_equal ids.size, ids.uniq.size
    cats = DFreelandAssets::Catalog.categories(@data)
    assert_equal 8, cats.size
    assert_equal DFreelandAssets::Catalog.count(@data), cats.sum { |c| c['count'] }
    assert cats.any? { |c| c['id'] == 'furniture' && c['ko'] == '가구' }
  end

  def test_parse_json_rejects_garbage
    assert_nil DFreelandAssets::Catalog.parse_json('')
    assert_nil DFreelandAssets::Catalog.parse_json('{bad json')
    assert_nil DFreelandAssets::Catalog.parse_json('{"assets": "nope"}')
    assert_nil DFreelandAssets::Catalog.parse_json(nil)
  end

  def test_korean_and_english_search
    ko = DFreelandAssets::Catalog.search(@data, '소파')
    assert_includes ko.first(5).map { |a| a['id'] }, 'modern-fabric-3seat-sofa'
    en = DFreelandAssets::Catalog.search(@data, 'sofa')
    assert_includes en.first(5).map { |a| a['id'] }, 'modern-fabric-3seat-sofa'
    cnc = DFreelandAssets::Catalog.search(@data, 'CNC 밀링')
    assert_includes cnc.map { |a| a['id'] }, 'industrial-cnc-milling-machine'
    wine = DFreelandAssets::Catalog.search(@data, 'wine cellar')
    assert_includes wine.first(3).map { |a| a['id'] }, 'wine-cellar-cabinet-oak'
    assert_empty DFreelandAssets::Catalog.search(@data, 'zzzz-no-such-asset-9999')
  end

  def test_multi_token_and_semantics
    both = DFreelandAssets::Catalog.search(@data, 'CNC 밀링')
    refute_empty both
    both.each do |a|
      hay = [a['titles']['ko'], a['titles']['en'], Array(a['tags']).join(' '), a['descriptions']['ko'].to_s, a['descriptions']['en'].to_s, a['id']].join(' ').downcase
      assert_includes hay, 'cnc'
      assert_includes hay, '밀링'
    end
  end

  def test_category_filter_and_sorting
    furn = DFreelandAssets::Catalog.search(@data, '', 'furniture')
    refute_empty furn
    assert furn.all? { |a| a['category']['id'] == 'furniture' }
    by_ko = DFreelandAssets::Catalog.search(@data, '', '가구')
    assert_equal furn.size, by_ko.size

    tri_desc = DFreelandAssets::Catalog.search(@data, '', '', 'triangles_desc')
    tris = tri_desc.map { |a| DFreelandAssets::Catalog.to_i(a['specs']['triangles']) }
    assert_equal tris.sort.reverse, tris

    tri_asc = DFreelandAssets::Catalog.search(@data, '', '', 'triangles_asc')
    tris_asc = tri_asc.map { |a| DFreelandAssets::Catalog.to_i(a['specs']['triangles']) }
    assert_equal tris_asc.sort, tris_asc

    qual = DFreelandAssets::Catalog.search(@data, '', '', 'quality')
    qs = qual.map { |a| DFreelandAssets::Catalog.to_i(a['quality']['score']) }
    assert_equal qs.sort.reverse, qs

    names = DFreelandAssets::Catalog.search(@data, '', '', 'name').map { |a| a['titles']['ko'] }
    assert_equal names.sort, names

    newest = DFreelandAssets::Catalog.search(@data, '', '', 'newest').map { |a| a['updated_at'].to_s }
    assert_equal newest.sort.reverse, newest

    limited = DFreelandAssets::Catalog.search(@data, '', '', 'relevance', 7)
    assert_equal 7, limited.size
  end

  def test_summary_release_asset
    asset = DFreelandAssets::Catalog.find_by_id(@data, 'wine-cellar-cabinet-oak')
    refute_nil asset
    s = DFreelandAssets::Catalog.summary(asset)
    assert_equal 'wine-cellar-cabinet-oak', s['id']
    assert_equal '2.50 × 0.81 × 2.73 m', s['dimensions_text']
    assert_equal 116_974, s['triangles']
    assert_equal 'CC BY 4.0', s['license_id']
    assert s['has_release']
    assert s['importable']
    assert_equal %w[obj stl glb zip], s['import_plans'].map { |p| p['kind'] }
    assert_includes s['formats'], 'OBJ'
    assert_includes s['attribution'], 'CC BY 4.0'
    assert_includes s['attribution'], 'wine-cellar-cabinet-oak'
    assert_equal 'https://raw.githubusercontent.com/rjswnto789-sketch/3dfreeland-assets/main/catalog/thumbs-jpg/wine-cellar-cabinet-oak.jpg', s['thumb_url']
  end

  def test_summary_web_only_asset
    asset = DFreelandAssets::Catalog.find_by_id(@data, 'vintage-lever-espresso-machine')
    refute_nil asset
    s = DFreelandAssets::Catalog.summary(asset)
    refute s['has_release']
    assert s['importable']
    assert_equal ['glb'], s['import_plans'].map { |p| p['kind'] }
    assert_includes s['import_plans'].first['label'], '웹 배포본'
    assert s['page_url'].end_with?('/model/vintage-lever-espresso-machine')
  end

  def test_import_plan_files_are_normalized
    asset = DFreelandAssets::Catalog.find_by_id(@data, 'wine-cellar-cabinet-oak')
    plans = DFreelandAssets::Catalog.import_plans(asset)
    obj_plan = plans[0]
    assert_equal 'obj', obj_plan['kind']
    roles = obj_plan['files'].map { |f| f['role'] }
    assert_equal %w[model material textures], roles
    obj_plan['files'].each do |f|
      assert_match(/\Ahttps:\/\/github\.com\//, f['url'])
      assert_equal 64, f['sha256'].length
      assert_operator f['bytes'], :>, 0
    end
    assert_equal true, obj_plan['files'][2]['optional']
    plans_all = @data['assets'].map { |a| DFreelandAssets::Catalog.import_plans(a) }
    assert_equal 130, plans_all.count { |pl| pl.first && pl.first['kind'] == 'obj' }
    importable = plans_all.count { |pl| !pl.empty? }
    assert_equal 281, importable # 130 Releases + 151 web GLB; 3 community-only assets link to their page
    no_link = @data['assets'].select { |a| DFreelandAssets::Catalog.import_plans(a).empty? }
    no_link.each do |a|
      s = DFreelandAssets::Catalog.summary(a)
      refute s['importable']
      assert_equal [], s['import_plans']
    end
  end

  def test_web_glb_entry_has_size_no_sha
    asset = DFreelandAssets::Catalog.find_by_id(@data, 'vintage-lever-espresso-machine')
    entries = DFreelandAssets::Catalog.import_plans(asset).first['files']
    assert_equal 1, entries.size
    e = entries.first
    assert_equal 'web_glb', e['source']
    assert_equal '', e['sha256']
    assert_equal DFreelandAssets::Catalog.to_i(asset['specs']['web_glb_bytes']), e['bytes']
    assert_equal "#{asset['id']}.glb", e['filename']
  end

  def test_safe_id_and_bad_assets
    assert_equal 'a_b_c', DFreelandAssets::Catalog.safe_id('a/b?c')
    assert_equal [], DFreelandAssets::Catalog.import_plans({})
    assert_equal [], DFreelandAssets::Catalog.import_plans(nil)
    assert_nil DFreelandAssets::Catalog.find_by_id(@data, 'nope')
  end
end

class HttpAndDownloaderTest < Minitest::Test
  def setup
    @tmp = Dir.mktmpdir('dfsu-cache-')
    ENV['DFREELAND_CACHE_DIR'] = @tmp
    DFreelandAssets::Cache.reset!
    @obj = "o cube\nv 0 0 0\n".b
    @sha = Digest::SHA256.hexdigest(@obj)
    @server = TinyHttpServer.new(
      '/obj' => @obj,
      '/r' => [:redirect, '/obj'],
      '/bad' => 'other content'
    )
    @server.instance_variable_get(:@routes)['/change'] = proc { @variable_body }
    @variable_body = @obj
  end

  def teardown
    @server.stop
    ENV.delete('DFREELAND_CACHE_DIR')
    DFreelandAssets::Cache.reset!
    FileUtils.rm_rf(@tmp)
  end

  def test_http_get_and_redirect_and_404
    res = DFreelandAssets::Http.get(@server.url('/obj'))
    assert res['ok']
    assert_equal 200, res['code']
    assert_equal @obj, res['body']
    res2 = DFreelandAssets::Http.get(@server.url('/r'))
    assert res2['ok'], 'redirect should be followed'
    assert_equal @obj, res2['body']
    res3 = DFreelandAssets::Http.get(@server.url('/missing'))
    refute res3['ok']
    assert_equal 404, res3['code']
    bad = DFreelandAssets::Http.get('file:///etc/passwd')
    refute bad['ok']
    assert_includes bad['error'], '지원하지 않는 URL'
    ftp = DFreelandAssets::Http.get('ftp://example.com/a')
    refute ftp['ok']
  end

  def test_verify_file
    path = File.join(@tmp, 'f.bin')
    File.binwrite(path, @obj)
    ok, = DFreelandAssets::Downloader.verify_file(path, @obj.bytesize, @sha)
    assert ok
    ok2, msg2 = DFreelandAssets::Downloader.verify_file(path, @obj.bytesize + 1, @sha)
    refute ok2
    assert_includes msg2, '크기 불일치'
    ok3, msg3 = DFreelandAssets::Downloader.verify_file(path, @obj.bytesize, '0' * 64)
    refute ok3
    assert_includes msg3, 'SHA-256 불일치'
    missing = DFreelandAssets::Downloader.verify_file(File.join(@tmp, 'nope'), 1, '')
    refute missing[0]
  end

  def test_store_entry_and_cache_reuse
    entry = { 'role' => 'model', 'format' => 'OBJ', 'filename' => '../evil/sofa.obj', 'bytes' => @obj.bytesize,
              'sha256' => @sha, 'url' => @server.url('/obj'), 'source' => 'github_release' }
    ok, path, sha, err = DFreelandAssets::Downloader.store_entry(entry, 'test-asset', @obj)
    assert ok, err
    assert_equal 'sofa.obj', File.basename(path)
    assert_equal @sha, sha
    ok2, path2, sha2 = DFreelandAssets::Downloader.cached_entry(entry, 'test-asset')
    assert ok2
    assert_equal path, path2
    assert_equal @sha, sha2
  end

  def test_store_entry_rejects_wrong_size_and_hash
    entry = { 'role' => 'model', 'format' => 'OBJ', 'filename' => 'sofa.obj', 'bytes' => @obj.bytesize + 5,
              'sha256' => @sha, 'url' => @server.url('/obj'), 'source' => 'github_release' }
    ok, path, _sha, err = DFreelandAssets::Downloader.store_entry(entry, 'a1', @obj)
    refute ok
    assert_nil path
    assert_includes err, '크기 불일치'
    entry2 = entry.merge('bytes' => @obj.bytesize, 'sha256' => 'f' * 64)
    ok2, _p2, _s2, err2 = DFreelandAssets::Downloader.store_entry(entry2, 'a1', @obj)
    refute ok2
    assert_includes err2, 'SHA-256 불일치'
    refute File.exist?(File.join(@tmp, 'models', 'a1', 'sofa.obj')), 'bad file must not be kept'
  end

  def test_fetch_entry_via_local_server
    entry = { 'role' => 'model', 'format' => 'OBJ', 'filename' => 'sofa.obj', 'bytes' => @obj.bytesize,
              'sha256' => @sha, 'url' => @server.url('/obj'), 'source' => 'github_release' }
    ok, path, sha, err = DFreelandAssets::Downloader.fetch_entry(entry, 'fetched')
    assert ok, err
    assert File.file?(path)
    assert_equal @sha, sha
    assert_equal 1, @server.hits['/obj']
    # second call reuses the cache — no HTTP hit
    ok2, _p2, _s2, = DFreelandAssets::Downloader.fetch_entry(entry, 'fetched')
    assert ok2
    assert_equal 1, @server.hits['/obj']
  end

  def test_web_glb_records_hash_and_detects_change
    entry = { 'role' => 'model', 'format' => 'GLB', 'filename' => 'web.glb', 'bytes' => @obj.bytesize,
              'sha256' => '', 'url' => @server.url('/change'), 'source' => 'web_glb' }
    ok, path, sha, err = DFreelandAssets::Downloader.fetch_entry(entry, 'web-asset')
    assert ok, err
    assert_equal @sha, sha
    rec = DFreelandAssets::Cache.read_verify('web-asset')
    key = DFreelandAssets::Downloader.entry_key(entry, 'web.glb')
    assert_equal @sha, rec[key]['sha256']
    # remote content changes (same byte size) → recorded hash no longer matches → rejected
    @variable_body = 'B' * @obj.bytesize
    File.binwrite(path, 'tampered')
    ok2, _p2, _s2, err2 = DFreelandAssets::Downloader.fetch_entry(entry, 'web-asset')
    refute ok2
    assert_includes err2, 'SHA-256 불일치'
  end

  def test_cache_catalog_roundtrip
    text = File.read(File.join(REPO_DIR, 'api', 'v1', 'assets.json'))
    saved = DFreelandAssets::Cache.save_catalog(text)
    assert saved
    assert_equal DFreelandAssets::Catalog.count(saved['data']), saved['meta']['count']
    again = DFreelandAssets::Cache.read_catalog
    assert_equal saved['meta']['fetched_at'], again['meta']['fetched_at']
    assert_equal text, again['text']
    DFreelandAssets::Cache.clear!
    assert_nil DFreelandAssets::Cache.read_catalog
  end
end

class ZipReaderTest < Minitest::Test
  def setup
    @tmp = Dir.mktmpdir('dfsu-zip-')
  end

  def teardown
    FileUtils.rm_rf(@tmp)
  end

  def test_extract_deflate_and_stored_entries
    zip = build_zip({
      'boucle_alb.jpg' => ('A' * 5000),
      'sub/README.txt' => "hello zip\n" * 30,
      '__MACOSX/._junk' => 'junk',
      'empty_folder/' => ''
    })
    path = File.join(@tmp, 't.zip')
    File.binwrite(path, zip)
    entries = DFreelandAssets::ZipReader.entries(path)
    assert_equal 4, entries.size
    ok, files, err = DFreelandAssets::ZipReader.extract(path, File.join(@tmp, 'out'))
    assert ok, err
    assert_equal ['boucle_alb.jpg', 'sub/README.txt'], files.sort
    assert_equal 'A' * 5000, File.binread(File.join(@tmp, 'out', 'boucle_alb.jpg'))
    assert_equal "hello zip\n" * 30, File.binread(File.join(@tmp, 'out', 'sub', 'README.txt'))
    refute File.exist?(File.join(@tmp, 'out', '__MACOSX', '._junk'))
  end

  def test_extract_stored_method
    zip = build_zip({ 'plain.txt' => 'stored data' }, method: 0)
    path = File.join(@tmp, 's.zip')
    File.binwrite(path, zip)
    ok, files, = DFreelandAssets::ZipReader.extract(path, File.join(@tmp, 'out2'))
    assert ok
    assert_equal ['plain.txt'], files
    assert_equal 'stored data', File.read(File.join(@tmp, 'out2', 'plain.txt'))
  end

  def test_rejects_path_traversal
    zip = build_zip({ '../../evil.txt' => 'pwned', '/abs.txt' => 'abs', 'ok/good.txt' => 'fine' })
    path = File.join(@tmp, 'e.zip')
    File.binwrite(path, zip)
    ok, files, = DFreelandAssets::ZipReader.extract(path, File.join(@tmp, 'out3'))
    assert ok
    assert_equal ['ok/good.txt'], files
    refute File.exist?(File.join(@tmp, 'evil.txt'))
    refute File.exist?('/abs.txt')
    assert_nil DFreelandAssets::ZipReader.safe_relative('../x')
    assert_nil DFreelandAssets::ZipReader.safe_relative('/etc/passwd')
    assert_equal 'a/b.txt', DFreelandAssets::ZipReader.safe_relative('a\\b.txt')
  end

  def test_invalid_zip
    path = File.join(@tmp, 'bad.zip')
    File.binwrite(path, 'not a zip file at all')
    assert_raises(DFreelandAssets::ZipReader::ZipError) { DFreelandAssets::ZipReader.entries(path) }
    ok, _files, err = DFreelandAssets::ZipReader.extract(path, File.join(@tmp, 'out4'))
    refute ok
    assert_includes err, 'ZIP'
  end
end

class ImporterMathTest < Minitest::Test
  def test_placement_translation
    assert_equal [-2.0, -1.0, -3.0], DFreelandAssets::Importer.placement_translation([-1, -2, 3], [5, 4, 9])
    assert_equal [0.0, 0.0, 0.0], DFreelandAssets::Importer.placement_translation([-1, -1, 0], [1, 1, 2])
    assert_equal [-1.0, -1.0, -5.5], DFreelandAssets::Importer.placement_translation([0, 0, 5.5], [2, 2, 8])
  end

  def test_import_options
    obj = DFreelandAssets::Importer.import_options('OBJ')
    assert_equal false, obj[:show_summary]
    assert_equal 'Meters', obj[:options][:units]
    assert_equal true, obj[:options][:swap_yz]
    assert_equal true, obj[:options][:texture_maps]
    stl = DFreelandAssets::Importer.import_options('stl')
    assert_equal true, stl[:options][:swap_yz]
    glb = DFreelandAssets::Importer.import_options('GLB')
    assert_equal({ :show_summary => false }, glb)
  end

  def test_pick_extracted_model_preference
    ext, path = DFreelandAssets::Importer.pick_extracted_model(%w[a/readme.txt a/model.stl a/model.obj b/other.obj])
    assert_equal '.obj', ext
    assert_equal 'a/model.obj', path
    ext2, path2 = DFreelandAssets::Importer.pick_extracted_model(%w[a/readme.txt a/model.stl])
    assert_equal '.stl', ext2
    assert_equal 'a/model.stl', path2
    ext3, path3 = DFreelandAssets::Importer.pick_extracted_model(%w[a/readme.txt])
    assert_nil ext3
    assert_nil path3
  end

  def test_attribute_values_use_asset_license
    asset = {
      'id' => 'custom', 'titles' => { 'ko' => '커스텀', 'en' => 'Custom' }, 'author' => '작가',
      'license' => { 'id' => 'CC BY-SA 4.0', 'url' => 'https://creativecommons.org/licenses/by-sa/4.0/' },
      'download' => { 'page_url' => 'https://example.test/model/custom' }
    }
    attrs = DFreelandAssets::Importer.attribute_values(asset, 'obj', '/tmp/x.obj', sha256: 'abc', source_url: 'https://x/y')
    assert_equal 'custom', attrs['df_asset_id']
    assert_equal 'CC BY-SA 4.0', attrs['df_license']
    assert_equal 'https://creativecommons.org/licenses/by-sa/4.0/', attrs['df_license_url']
    assert_includes attrs['df_attribution'], 'CC BY-SA 4.0'
    assert_equal 'OBJ', attrs['df_format']
    assert_equal 'abc', attrs['df_import_sha256']
    assert_equal 'https://x/y', attrs['df_import_url']
    assert_equal DFreelandAssets::ADDON_VERSION, attrs['df_plugin_version']
  end
end

class PipelineTest < Minitest::Test
  OBJ = "o cube\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n".b
  MTL = "newmtl mat\nmap_Kd boucle_alb.jpg\n".b
  TEX_ZIP = build_zip({ 'boucle_alb.jpg' => ('J' * 2048), 'README.txt' => 'textures' })
  STL = "solid cube\nendsolid cube\n".b
  GLB = ("glTF" + "\x00" * 64 + 'binaryglb').b
  COMPLETE = build_zip({ 'model/sofa.obj' => OBJ, 'model/sofa.mtl' => MTL, 'boucle_alb.jpg' => ('K' * 512) })

  def setup
    @tmp = Dir.mktmpdir('dfsu-pipe-')
    ENV['DFREELAND_CACHE_DIR'] = @tmp
    DFreelandAssets::Cache.reset!
    @data = DFreelandAssets::Catalog.parse_json(File.read(File.join(REPO_DIR, 'api', 'v1', 'assets.json')))
    @routes = {
      '/obj' => OBJ, '/mtl' => MTL, '/tex' => TEX_ZIP, '/stl' => STL, '/glb' => GLB,
      '/complete' => COMPLETE, '/webglb' => GLB, '/bad.mtl' => MTL
    }
    @server = TinyHttpServer.new(@routes)
  end

  def teardown
    @server.stop
    ENV.delete('DFREELAND_CACHE_DIR')
    DFreelandAssets::Cache.reset!
    FileUtils.rm_rf(@tmp)
  end

  def release_asset
    asset = deep_copy(DFreelandAssets::Catalog.find_by_id(@data, 'wine-cellar-cabinet-oak'))
    files = [
      catalog_file({ format: 'GLB', filename: 'sofa.glb', bytes: GLB, path: '/glb' }, @server),
      catalog_file({ format: 'OBJ', filename: 'sofa.obj', bytes: OBJ, path: '/obj' }, @server),
      catalog_file({ format: 'MTL', filename: 'sofa.mtl', bytes: MTL, path: '/mtl' }, @server),
      catalog_file({ format: 'STL', filename: 'sofa.stl', bytes: STL, path: '/stl' }, @server),
      catalog_file({ format: 'TEXTURE_2K', filename: 'sofa_textures_2k.zip', bytes: TEX_ZIP, path: '/tex' }, @server),
      catalog_file({ format: 'COMPLETE', filename: 'sofa_complete.zip', bytes: COMPLETE, path: '/complete' }, @server)
    ]
    asset['download']['github_files'] = files
    asset
  end

  def web_asset(sha_override = nil)
    asset = deep_copy(DFreelandAssets::Catalog.find_by_id(@data, 'vintage-lever-espresso-machine'))
    asset['download']['github_files'] = []
    asset['download']['web_glb_url'] = @server.url('/webglb')
    asset['specs']['web_glb_bytes'] = GLB.bytesize
    asset['_sha_override'] = sha_override if sha_override
    asset
  end

  def run_pipeline(asset, model: FakeModel.new, transport: TestTransport.new)
    progress = []
    importer = DFreelandAssets::AssetImporter.new(model: model, transport: transport,
                                                  progress: ->(p) { progress << p })
    importer.start(asset)
    [importer.result, model, transport, progress]
  end

  def test_obj_import_full_flow
    asset = release_asset
    result, model, transport, progress = run_pipeline(asset)
    assert result['ok'], result['error']
    assert_equal 'obj', result['plan']
    assert_equal 'OBJ', result['format']
    assert_equal 'sofa.obj', result['file']
    assert_equal Digest::SHA256.hexdigest(OBJ), result['sha256']
    assert_equal DFreelandAssets::Catalog.attribution(asset), result['attributes']['df_attribution']
    assert_equal 'CC BY 4.0', result['attributes']['df_license']
    assert_equal 'wine-cellar-cabinet-oak', result['attributes']['df_asset_id']

    # model.import called with meter units + Y/Z swap for the Y-up OBJ
    call = model.import_calls.first
    assert_equal 'sofa.obj', File.basename(call[:path])
    assert_equal true, call[:opts][:options][:swap_yz]
    assert_equal 'Meters', call[:opts][:options][:units]

    # group placed at XY origin with bottom z=0 (bounds were [-1,-2,3]..[5,4,9])
    group = model.entities.to_a.first
    assert_instance_of FakeGroup, group
    assert_equal [-2.0, -1.0, -3.0], result['translation']
    bb = group.bounds
    assert_in_delta 0.0, bb.min.z, 1e-9
    assert_in_delta 0.0, (bb.min.x + bb.max.x) / 2.0, 1e-9
    assert_in_delta 0.0, (bb.min.y + bb.max.y) / 2.0, 1e-9
    assert_equal '3DFreeland — 대형 원목 와인 셀러 & 진열장', result['entity_name']

    # attributes in AttributeDictionary("3DFreeland")
    dict = group.attribute_dictionary('3DFreeland')
    assert_equal 'wine-cellar-cabinet-oak', dict['df_asset_id']
    assert_equal 'CC BY 4.0', dict['df_license']
    assert_includes dict['df_attribution'], '3DFreeland'
    assert_equal 'OBJ', dict['df_format']
    assert_equal Digest::SHA256.hexdigest(OBJ), dict['df_import_sha256']
    assert_equal 'wine-cellar-cabinet-oak', group.definition.attrs['3DFreeland']['df_asset_id']

    # selection / operations / zoom
    assert_equal [group], model.selection.items
    assert_equal [[:start, '3DFreeland 에셋 임포트'], [:commit]], model.operations
    assert_equal group, model.active_view.zoomed

    # texture zip extracted next to the OBJ (so the MTL map_Kd resolves)
    model_dir = DFreelandAssets::Cache.model_dir('wine-cellar-cabinet-oak')
    assert File.file?(File.join(model_dir, 'boucle_alb.jpg'))
    assert File.file?(File.join(model_dir, 'sofa.obj'))
    assert File.file?(File.join(model_dir, 'sofa.mtl'))

    # progress phases recorded
    phases = progress.map { |p| p['phase'] }
    assert_includes phases, 'download'
    assert_includes phases, 'verified'
    assert_includes phases, 'extract'
    assert_includes phases, 'import'
    assert_equal 'done', phases.last
    assert_equal 3, transport.calls.size, 'OBJ + MTL + TEXTURE_2K downloads'
  end

  def test_obj_size_m_is_in_metres
    result, = run_pipeline(release_asset)
    assert_equal [0.152, 0.152, 0.152], result['size_m'] # 6 inches = 0.1524 m
  end

  def test_sha_mismatch_falls_back_to_stl
    asset = release_asset
    # corrupt the OBJ hash in the catalog
    obj_entry = asset['download']['github_files'].find { |f| f['format'] == 'OBJ' }
    obj_entry['sha256'] = 'a' * 64
    result, model, = run_pipeline(asset)
    assert result['ok'], result['error']
    assert_equal 'stl', result['plan']
    assert_equal 'STL', result['format']
    assert_equal 1, result['tried'].size
    assert_equal 'obj', result['tried'].first['kind']
    assert_includes result['tried'].first['error'], 'SHA-256 불일치'
    assert_equal '3DFreeland — 대형 원목 와인 셀러 & 진열장', result['entity_name']
  end

  def test_obj_download_404_falls_back
    asset = release_asset
    asset['download']['github_files'].find { |f| f['format'] == 'OBJ' }['url'] = @server.url('/missing-obj')
    result, = run_pipeline(asset)
    assert result['ok'], result['error']
    assert_equal 'stl', result['plan']
    assert_includes result['tried'].first['error'], 'HTTP 404'
  end

  def test_texture_download_failure_is_optional
    asset = release_asset
    asset['download']['github_files'].find { |f| f['format'] == 'TEXTURE_2K' }['url'] = @server.url('/missing-tex')
    result, = run_pipeline(asset)
    assert result['ok'], result['error']
    assert_equal 'obj', result['plan']
    assert result['warnings'].any? { |w| w.include?('HTTP 404') }, result['warnings'].inspect
  end

  def test_all_formats_fail_then_zip_plan_used
    asset = release_asset
    asset['download']['github_files'].each do |f|
      f['url'] = @server.url('/missing') unless %w[COMPLETE].include?(f['format'])
    end
    result, = run_pipeline(asset)
    assert result['ok'], result['error']
    assert_equal 'zip', result['plan']
    assert_equal 'OBJ', result['format']
    assert_equal 'sofa.obj', result['file']
    kinds = result['tried'].map { |t| t['kind'] }
    assert_equal %w[obj stl glb], kinds
  end

  def test_glb_unsupported_falls_through_to_zip_or_fails
    asset = release_asset
    asset['download']['github_files'].find { |f| f['format'] == 'OBJ' }['url'] = @server.url('/missing')
    asset['download']['github_files'].find { |f| f['format'] == 'STL' }['url'] = @server.url('/missing')
    model = FakeModel.new(glb_ok: false)
    result, = run_pipeline(asset, model: model)
    assert result['ok'], result['error']
    assert_equal 'zip', result['plan']
    glb_try = result['tried'].find { |t| t['kind'] == 'glb' }
    assert glb_try
    assert_includes glb_try['error'], 'SketchUp 2024'
  end

  def test_web_only_asset_glb_supported
    model = FakeModel.new(glb_ok: true)
    result, _model, _transport, = run_pipeline(web_asset, model: model)
    assert result['ok'], result['error']
    assert_equal 'glb', result['plan']
    assert_equal 'GLB', result['format']
    assert_includes result['plan_label'], '웹 배포본'
    dict = model.entities.to_a.first.attribute_dictionary('3DFreeland')
    assert_equal 'vintage-lever-espresso-machine', dict['df_asset_id']
    rec = DFreelandAssets::Cache.read_verify('vintage-lever-espresso-machine')
    glb_records = rec.select { |k, _| k.start_with?('GLB:') }
    refute_empty glb_records
    assert_equal Digest::SHA256.hexdigest(GLB), glb_records.values.first['sha256']
  end

  def test_web_only_asset_glb_unsupported_shows_hint
    model = FakeModel.new(glb_ok: false)
    result, = run_pipeline(web_asset, model: model)
    refute result['ok']
    assert_includes result['error'], 'GLB'
    assert_includes result['hint'], 'SketchUp 2024.0 이상'
    assert_includes result['page_url'], 'vintage-lever-espresso-machine'
    assert_equal ['glb'], result['tried'].map { |t| t['kind'] }
  end

  def test_cached_files_are_reused_on_second_import
    asset = release_asset
    model1 = FakeModel.new
    transport1 = TestTransport.new
    r1, = run_pipeline(asset, model: model1, transport: transport1)
    assert r1['ok'], r1['error']
    assert_equal 3, transport1.calls.size

    model2 = FakeModel.new
    transport2 = TestTransport.new
    r2, _m2, t2, progress2 = run_pipeline(asset, model: model2, transport: transport2)
    assert r2['ok'], r2['error']
    assert_equal 0, t2.calls.size, 'second run must reuse verified cache'
    assert progress2.any? { |p| p['phase'] == 'cached' }
  end

  def test_import_failure_aborts_operation_and_falls_back
    asset = release_asset
    model = FakeModel.new(glb_ok: true)
    model.fail_import = true
    result, = run_pipeline(asset, model: model)
    refute result['ok']
    assert_equal %w[obj stl glb zip], result['tried'].map { |t| t['kind'] }
    assert model.operations.include?([:abort]) || model.operations.empty?,
           'a failed model.import must not leave an open operation'
  end

  def test_cancel_stops_pipeline
    asset = release_asset
    model = FakeModel.new(glb_ok: true)
    transport = TestTransport.new
    deferred = nil
    deferred = DFreelandAssets::AssetImporter.new(
      model: model, transport: transport,
      defer: lambda { |&_blk|
        deferred.cancel # first checkpoint after the first downloaded file
      }
    )
    deferred.start(asset)
    refute deferred.result['ok']
    assert_equal true, deferred.result['cancelled']
  end

  def test_no_importable_files
    asset = { 'id' => 'no-files', 'titles' => { 'ko' => '없음', 'en' => 'None' }, 'download' => { 'github_files' => [] } }
    result, = run_pipeline(asset, model: FakeModel.new)
    refute result['ok']
    assert_includes result['error'], '임포트할 수 있는 파일'
  end

  def test_result_when_model_import_raises
    asset = release_asset
    model = FakeModel.new(glb_ok: true)
    def model.import(_path, _opts)
      raise 'boom'
    end
    result, = run_pipeline(asset, model: model)
    refute result['ok']
    assert_equal 4, result['tried'].size
    assert_includes result['error'], 'boom'
  end
end
