"""Puts new United Illuminating numbers in ui_numbers.txt and checks them against UI's own total.

python outages/set_ui.py "12/29/2026 4:01 AM" TOTAL n1 n2 ... n17
The 17 numbers are 'Current Num Out' in the order of the UI page (Ansonia first, Woodbridge last).
"""
import sys
from datetime import datetime
from pathlib import Path
F = Path(__file__).parent / 'ui_numbers.txt'
TOWNS = ['ANSONIA','BRIDGEPORT','DERBY','EAST HAVEN','EASTON','FAIRFIELD','HAMDEN','MILFORD','NEW HAVEN',
         'NORTH BRANFORD','NORTH HAVEN','ORANGE','SHELTON','STRATFORD','TRUMBULL','WEST HAVEN','WOODBRIDGE']
when, total, *n = sys.argv[1:]
datetime.strptime(when, '%m/%d/%Y %I:%M %p')
n = [int(x.replace(',', '')) for x in n]
if len(n) != 17 or sum(n) != int(total.replace(',', '')):
    sys.exit(f'STOP: {len(n)} towns add up to {sum(n)}, UI says {total}. Nothing changed.')
notes = [l for l in F.read_text().splitlines() if l.startswith('#')]
F.write_text('\n'.join(notes + [f'TIME: {when}'] + [f'{t} {v}' for t, v in zip(TOWNS, n)]) + '\n')
print('UI', when, 'total', sum(n))
