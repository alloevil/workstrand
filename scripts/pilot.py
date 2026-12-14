"""Aggregate an operator's private daily counts. Never read note contents."""
import csv
from datetime import date, timedelta
import json
from pathlib import Path
import sys

PAIRS = [('reminders', 'falseReminders'), ('autoClosures', 'wrongClosures'),
         ('reviewedItems', 'correctedItems')]
TIMES = ['baselineSeconds', 'assistedSeconds']
FIELDS = ['day'] + [k for pair in PAIRS for k in pair] + TIMES


def window(end):
    last = date.fromisoformat(end)
    if last.isoformat() != end:
        raise ValueError()
    return [(last - timedelta(days=i)).isoformat() for i in reversed(range(30))]


def aggregate(stream, end):
    days = window(end)
    reader = csv.DictReader(stream)
    if reader.fieldnames != FIELDS:
        raise ValueError()
    count = dict.fromkeys(FIELDS[1:], 0)
    seen = set()
    measured = covered = 0
    for row in reader:
        day = row['day']
        if day in seen or day not in days or None in row or None in row.values():
            raise ValueError()
        seen.add(day)
        if all(row[k] == '' for k in count):
            continue
        timed = any(row[k] for k in TIMES)
        for key in count:
            if not timed and key in TIMES:
                continue
            value = row[key]
            if not value.isascii() or not value.isdecimal() or len(value) > 9:
                raise ValueError()
            count[key] += int(value)
        if any(int(row[b]) > int(row[a]) for a, b in PAIRS):
            raise ValueError()
        if timed and any(not 0 < int(row[k]) <= 86400 for k in TIMES):
            raise ValueError()
        measured += int(timed)
        covered += 1
    metrics = {b: dict(count=count[b], reviewed=count[a],
                       rate=count[b] / count[a] if count[a] else None) for a, b in PAIRS}
    return dict(start=days[0], end=end, loggedDays=covered, pairedDays=measured, **metrics,
                savedSeconds=count[TIMES[0]] - count[TIMES[1]] if measured else None)


def main(args):
    try:
        mode, path, end = args
        if mode == '--template':
            days = window(end)
            with Path(path).open('x', newline='', encoding='utf-8') as stream:
                writer = csv.DictWriter(stream, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(dict(day=day) for day in days)
        elif mode == '--report':
            with Path(path).open(encoding='utf-8-sig', newline='') as stream:
                print(json.dumps(aggregate(stream, end), indent=2))
        else:
            raise ValueError()
    except (ValueError, OSError, csv.Error, OverflowError):
        sys.exit('Check mode, private CSV and end date. Existing files cannot be overwritten.')


if __name__ == '__main__':
    main(sys.argv[1:])
