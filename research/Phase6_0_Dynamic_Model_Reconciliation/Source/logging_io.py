"""Disk recording for offline runs only."""
import csv
def save(path,records):
    if not records:raise ValueError('empty experiment')
    fields=list(dict.fromkeys(k for r in records for k in r))
    with path.open('w',newline='',encoding='utf-8-sig') as handle:
        writer=csv.DictWriter(handle,fieldnames=fields)
        writer.writeheader();writer.writerows(records)
