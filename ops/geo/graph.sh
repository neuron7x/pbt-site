#!/usr/bin/env bash
# Граф доріг, індекс поселень і числова перевірка з одного екстракту OSM — той самий скрипт для передпольотної проби на
# малому екстракті, для повної збірки (geo-build.yml) і для репетиції на комп'ютері розробника. Fail-closed.
#
#   graph.sh <екстракт.osm.pbf> <каталог результату> <еталон.json> <мін. поселень> <мін. міст>
#   STAGES="graph places verify" (типово всі): places потребує osmium-tool; graph і verify — лише pyvalhalla на PATH.
set -euo pipefail
pbf=$(realpath "$1"); out=$(realpath -m "$2"); ref=$(realpath "$3"); min_places=$4; min_cities=$5
here=$(cd -P -- "$(dirname -- "$0")" && pwd)
stages=${STAGES:-graph places verify}
mkdir -p "$out"
work=$(mktemp -d "$out/.work.XXXXXX"); trap 'rm -rf "$work"' EXIT

if [[ " $stages " == *" graph "* ]]; then
  # pyvalhalla 3.9: valhalla_build_config пише повну конфігурацію; каталог тайлів мусить існувати до збірки.
  mkdir -p "$work/tiles"
  valhalla_build_config --mjolnir-tile-dir "$work/tiles" --mjolnir-tile-extract "$out/valhalla_tiles.tar" > "$work/valhalla.json"
  valhalla_build_tiles -c "$work/valhalla.json" "$pbf" > "$work/build.log" 2>&1 || { tail -40 "$work/build.log"; exit 1; }
  [ -n "$(find "$work/tiles" -name '*.gph' -print -quit)" ] || { echo 'graph: жодного тайла'; exit 1; }
  valhalla_build_extract -c "$work/valhalla.json" -v --overwrite
  test -s "$out/valhalla_tiles.tar"
fi
if [[ " $stages " == *" places "* ]]; then
  osmium tags-filter "$pbf" n/place=city,town,village,hamlet -o "$work/places.osm.pbf"
  osmium export "$work/places.osm.pbf" -f geojsonseq -x print_record_separator=false --geometry-types=point \
    | python "$here/places.py" --out "$out/places.json" --min "$min_places" --min-cities "$min_cities"
fi
if [[ " $stages " == *" verify "* ]]; then
  python "$here/verify_routes.py" --tiles "$out/valhalla_tiles.tar" --reference "$ref" --out "$out/route-check.json"
fi
