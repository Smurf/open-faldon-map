#! /bin/bash
#
rm -f db/faldon-data.sqlite
python3 objects-scraper.py
python3 monsters-scraper.py
python3 spawns-scraper.py
python3 util/generate-datatables.py
python3 util/generate-faldonpedia.py
