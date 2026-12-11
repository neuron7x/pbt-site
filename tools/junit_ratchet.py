#!/usr/bin/env python3
"""Храповик тестів відносно бази: JUnit гілки не може мовчки втратити те, що виконувалось на незмінному main.

Абсолютний поріг `min_tests` (config/evidence-policy.json) пропускає розмиття: 390 з 1972 випадків проходять.
Тут оракул відносний: кожна ідентичність `classname::name` з JUnit бази мусить бути в JUnit гілки
з не меншою кількістю випадків. Виняток — лише запис у config/test-removals.json з причиною:
  kind=removed — тест прибрано свідомо; його ідентичності в гілці бути НЕ може (запис не є дозволом «про запас»);
  kind=reduced — параметризацію звужено; у гілці лишається щонайменше min_cases випадків.
Вихід: 0 — прийнято, 1 — відхилено (перелік у stdout). Нічого не виправляє і не записує.
Кожен застосований запис друкується як попередження GitHub Actions (::warning::): запис не має незалежного
затвердження, тож принаймні не лишається непоміченим.
"""
import argparse
import json
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

SCHEMA = 'pbt-test-removals-v1'
KINDS = ('removed', 'reduced')
MIN_REASON = 12


class Rejected(ValueError):
    pass


def require(condition, code):
    if not condition:
        raise Rejected(code)


def identities(raw: bytes) -> dict:
    """{classname::name-без-параметра: кількість випадків}; небезпечний або неповний JUnit відхиляється."""
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        raise Rejected('unsafe_junit') from None
    require(len(raw) < 8 * 1024 * 1024 and '<!DOCTYPE' not in text and '<!ENTITY' not in text, 'unsafe_junit')
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        raise Rejected('unparsable_junit') from None
    cases = root.findall('.//testcase')
    require(len(cases) > 0, 'empty_junit')
    seen = {}
    for case in cases:
        classname, name = case.get('classname'), case.get('name')
        require(bool(classname) and bool(name), 'junit_testcase_identity_missing')
        key = f"{classname}::{name.split('[', 1)[0]}"
        seen[key] = seen.get(key, 0) + 1
    return seen


def load_removals(raw: bytes) -> dict:
    try:
        doc = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise Rejected('unparsable_removals') from None
    require(isinstance(doc, dict) and doc.get('schema') == SCHEMA and isinstance(doc.get('entries'), list), 'invalid_removals_schema')
    entries = {}
    for entry in doc['entries']:
        require(isinstance(entry, dict) and isinstance(entry.get('id'), str) and '::' in entry['id'], 'invalid_removal_id')
        require(entry['id'] not in entries, 'duplicate_removal_' + entry['id'])
        require(entry.get('kind') in KINDS, 'invalid_removal_kind_' + entry['id'])
        reason = entry.get('reason')
        require(isinstance(reason, str) and len(reason.strip()) >= MIN_REASON, 'removal_without_reason_' + entry['id'])
        if entry['kind'] == 'reduced':
            floor = entry.get('min_cases')
            require(isinstance(floor, int) and not isinstance(floor, bool) and floor >= 1, 'invalid_min_cases_' + entry['id'])
        entries[entry['id']] = entry
    return entries


def verdict(base: dict, head: dict, removals: dict) -> list:
    """Перелік порушень; порожній — прийнято."""
    faults = []
    for key, entry in sorted(removals.items()):
        if entry['kind'] == 'removed' and key in head:
            faults.append(f'removal_contradicted {key}: записано як прибраний, але виконується в гілці')
        if entry['kind'] == 'reduced' and head.get(key, 0) < entry['min_cases']:
            faults.append(f"reduced_below_floor {key}: {head.get(key, 0)} < {entry['min_cases']}")
    for key, count in sorted(base.items()):
        now = head.get(key, 0)
        if now >= count:
            continue
        if key not in removals:      # невідповідний вид запису вже відхилено вище: removed при живому тесті, reduced нижче межі
            faults.append(f"{'test_lost' if now == 0 else 'cases_lost'} {key}: у базі {count}, у гілці {now}, запису немає")
    return faults


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    ap.add_argument('--base', type=Path, required=True)
    ap.add_argument('--head', type=Path, required=True)
    ap.add_argument('--removals', type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        base, head = identities(args.base.read_bytes()), identities(args.head.read_bytes())
        removals = load_removals(args.removals.read_bytes())
        faults = verdict(base, head, removals)
    except (Rejected, OSError) as exc:
        print('RATCHET REJECTED', exc)
        return 1
    for fault in faults:
        print(fault)
    # Запис у маніфесті ніхто, крім автора PR, не затверджує — тому кожен ЗАСТОСОВАНИЙ запис оголошується попередженням
    # у перевірках PR: власник бачить, який тест зник і з якою причиною, не читаючи diff маніфесту.
    for key in sorted(k for k in removals if base.get(k, 0) > head.get(k, 0)):
        print(f"::warning title=Тест прибрано або звужено за записом::{key} ({removals[key]['kind']}): {' '.join(removals[key]['reason'].split())}")
    total = f'база {sum(base.values())} випадків / {len(base)} ідентичностей; гілка {sum(head.values())} / {len(head)}'
    print(('RATCHET REJECTED ' if faults else 'RATCHET PASS ') + total)
    return 1 if faults else 0


if __name__ == '__main__':
    sys.exit(main())
