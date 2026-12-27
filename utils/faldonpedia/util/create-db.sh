#! /bin/bash
#
rm -f db/faldon-data.sqlite
python3 objects-scraper.py
python3 monsters-scraper.py
