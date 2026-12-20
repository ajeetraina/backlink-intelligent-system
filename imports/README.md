# imports/

Drop exports here for local imports. This folder is git-ignored (except this file) because exports can
contain private Search Console data.

```bash
bis import gsc imports/collabnix-latest-links.csv --website collabnix
bis import gsc-performance imports/collabnix-dates.csv --website collabnix      # private
bis import backlinks imports/ahrefs-backlinks.csv --vendor ahrefs --website collabnix
bis import backlinks imports/kodekloud-ahrefs.csv --vendor ahrefs --website collabnix --competitor kodekloud.com
bis import metrics imports/moz-overview.csv --vendor moz --domain collabnix.com --as-of 2026-12-01
bis import urls imports/google-alerts-urls.txt --website collabnix --reason "Google Alerts"
```
