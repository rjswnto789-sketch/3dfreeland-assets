# frozen_string_literal: true
#
# 3DFreeland Free 3D Assets — SketchUp Extension loader (v1.0.0)
#
# This file is installed into SketchUp's Plugins folder (by Extension Manager
# from 3dfreeland_sketchup_extension.rbz) and registers the extension. The
# implementation lives in the sibling `dfreeland_assets/` folder:
#
#   dfreeland_assets/main.rb        UI::HtmlDialog window, menus, toolbar, bridges
#   dfreeland_assets/api_client.rb  catalog fetch/cache, Korean+English search, file plans
#   dfreeland_assets/importer.rb    download → size/SHA-256 verify → unzip → Sketchup import
#   dfreeland_assets/html/          browser UI (search, thumbnails, metadata, CC BY 4.0)
#
# Code license: MIT. Imported 3D assets: CC BY 4.0 (credit 3DFreeland).

require 'sketchup.rb'
require 'extensions.rb'

module DFreelandAssets
  EXTENSION_NAME = '3DFreeland Free 3D Assets'
  PLUGIN_VERSION = '1.0.0'
  PLUGIN_ROOT = File.dirname(__FILE__)
  PLUGIN_DIR = File.join(PLUGIN_ROOT, 'dfreeland_assets')

  unless file_loaded?(__FILE__)
    extension = SketchupExtension.new(EXTENSION_NAME, File.join(PLUGIN_DIR, 'main.rb'))
    extension.version = PLUGIN_VERSION
    extension.creator = '최건주 (3DFreeland)'
    extension.copyright = '© 2026 3DFreeland — code MIT, 3D assets CC BY 4.0'
    extension.description = 'Search 284+ free CC BY 4.0 3D assets (3DFreeland) and import them into your model with one click — OBJ + MTL + 2K textures with size/SHA-256 verification, STL/ZIP fallback, or GLB on SketchUp 2024+.'
    Sketchup.register_extension(extension, true)
    file_loaded(__FILE__)
  end
end
