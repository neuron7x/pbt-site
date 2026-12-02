#!/usr/bin/env python3
"""Колірні токени: літерал кольору в web/css/*.css дозволено лише у блоках генераторів (ref, sky, crane)
і в явному білому списку tests/color_tokens.json (відео, лого, precision — кожен запис з обґрунтуванням).

Усе інше — або дефект, або записаний у той самий json борг («debt»), який може лише зменшуватися:
  * літерал поза блоками, білим списком і боргом → червоне;
  * запис боргу, якого вже немає в CSS → червоне (борг треба викреслити: ратчет униз);
  * --base SHA: сума боргу в HEAD не більша, ніж у tests/color_tokens.json на SHA.
  --strict ігнорує борг: показує, скільки лишилося до цільового стану «нуль літералів».
  --write-debt перезаписує борг поточним інвентарем (дозволено лише разом із ратчетом --base у CI).
Коди виходу: 0 — зелене, 1 — червоне.
"""
import argparse
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSS_DIR = ROOT / 'web' / 'css'
POLICY = ROOT / 'tests' / 'color_tokens.json'
GENERATORS = ('ref', 'sky', 'crane')

NAMED = ('aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown burlywood '
         'cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray '
         'darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen '
         'darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue '
         'firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew '
         'hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan '
         'lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray '
         'lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue '
         'mediumorchid mediumpurple mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred '
         'midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid '
         'palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple '
         'rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue '
         'slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white '
         'whitesmoke yellow yellowgreen').split()
LITERAL = re.compile(r'#[0-9a-fA-F]{8}\b|#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3,4}\b'
                     r'|(?<![-\w])(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\([^()]*\)'
                     r'|(?<![-\w])(?:' + '|'.join(NAMED) + r')(?![-\w])', re.I)
OPAQUE = re.compile(r'url\(\s*(?:"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[^)\'"]*)\s*\)'
                    r'|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')   # url() і рядки — не кольори


def _blank(text, a, b):
    """Замінити ділянку пробілами, зберігши переноси (номери рядків лишаються правдивими)."""
    return text[:a] + re.sub(r'[^\n]', ' ', text[a:b]) + text[b:]


def strip_generated(css, name):
    for tag in GENERATORS:
        begin = re.compile(r'/\*\s*' + tag + r':begin\b[^*]*\*/')
        end = '/* ' + tag + ':end */'
        m = begin.search(css)
        if not m:
            continue
        stop = css.find(end, m.end())
        if stop < 0 or begin.search(css, m.end()):
            raise ValueError(f'{name}: generator block {tag} malformed')
        css = _blank(css, m.start(), stop + len(end))
    return css


def declarations(css, name):
    """(рядок, ланцюг селекторів, властивість, значення) кожної декларації; коментарі знешкоджено, у рядках і url() — дужки."""
    css = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group()), css, flags=re.S)
    css = OPAQUE.sub(lambda m: re.sub(r'[{};]', ' ', m.group()), css)   # дужки в рядках/url() не ріжуть правила
    stack, buf, line, start_line = [], '', 1, 1
    for ch in css:
        if ch == '{':
            stack.append(' '.join(buf.split()))
            buf = ''
        elif ch in ';}':
            decl = buf.strip()
            if ':' in decl and stack:
                prop, value = decl.split(':', 1)
                yield start_line, ' > '.join(stack), ' '.join(prop.split()), ' '.join(value.split())
            buf = ''
            if ch == '}':
                if not stack:
                    raise ValueError(f'{name}:{line}: unbalanced }}')
                stack.pop()
        else:
            if not buf.strip():
                start_line = line
            buf += ch
        if ch == '\n':
            line += 1
    if stack:
        raise ValueError(f'{name}: unbalanced {{')


def inventory(css_dir=CSS_DIR):
    found = []
    for path in sorted(Path(css_dir).glob('*.css')):
        css = strip_generated(path.read_text(encoding='utf-8'), path.name)
        for line, sel, prop, value in declarations(css, path.name):
            for lit in LITERAL.findall(OPAQUE.sub(' ', value)):
                found.append({'file': path.name, 'line': line, 'selector': sel, 'property': prop,
                              'literal': ' '.join(lit.lower().split())})
    return found


def key(item):
    return f"{item['file']}|{item['selector']}|{item['property']}|{item['literal']}"


def whitelisted(item, whitelist):
    return next((w['id'] for w in whitelist if re.search(w['selector_regex'], item['selector'])
                 and re.search(w.get('property_regex', ''), item['property'])), None)


def check(policy, found, strict=False):
    whitelist, debt = policy['whitelist'], Counter() if strict else Counter(policy['debt'])
    for w in whitelist:
        if not {'id', 'selector_regex', 'reason'} <= set(w) <= {'id', 'selector_regex', 'property_regex', 'reason'} \
                or len(w['reason']) < 40:
            raise ValueError(f'whitelist entry needs id, selector_regex and a real reason: {w}')
    if {w['id'] for w in whitelist} - {'video', 'logo', 'precision'}:
        raise ValueError('whitelist may contain only video, logo and precision')
    seen, red = Counter(), []
    for item in found:
        if whitelisted(item, whitelist):
            continue
        k = key(item)
        seen[k] += 1
        if seen[k] > debt.get(k, 0):
            red.append(f"{item['file']}:{item['line']} {item['literal']} in `{item['selector'][:90]}` {{{item['property']}}}")
    stale = sorted(k for k, n in debt.items() if seen[k] < n)
    return red, stale


def debt_of(policy_text):
    return sum(json.loads(policy_text)['debt'].values())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--css-dir', default=str(CSS_DIR))
    ap.add_argument('--policy', default=str(POLICY))
    ap.add_argument('--strict', action='store_true')
    ap.add_argument('--base', help='git revision whose debt total HEAD must not exceed')
    ap.add_argument('--write-debt', action='store_true')
    args = ap.parse_args(argv)
    policy = json.loads(Path(args.policy).read_text(encoding='utf-8'))
    found = inventory(args.css_dir)
    if args.write_debt:
        policy['debt'] = dict(sorted(Counter(key(i) for i in found if not whitelisted(i, policy['whitelist'])).items()))
        Path(args.policy).write_text(json.dumps(policy, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
        print(f"debt rewritten: {sum(policy['debt'].values())} literals")
        return 0
    red, stale = check(policy, found, args.strict)
    for r in red[:60]:
        print('LITERAL', r)
    for s in stale[:60]:
        print('STALE-DEBT (literal gone: delete it from tests/color_tokens.json)', s)
    total = sum(policy['debt'].values())
    rc = 1 if red or stale else 0
    if args.base:
        try:
            base_text = subprocess.run(['git', 'show', f'{args.base}:tests/color_tokens.json'], cwd=ROOT, check=True,
                                       capture_output=True, text=True).stdout
            base_total = debt_of(base_text)
        except subprocess.CalledProcessError:
            base_total = None        # на базі ще немає політики: першу фіксацію приймаємо, далі — лише вниз
        if base_total is not None and total > base_total:
            print(f'DEBT-GREW: {total} > {base_total} at {args.base}')
            rc = 1
    print(f"color tokens: {'RED' if rc else 'GREEN'}; literals outside generators {len(found)}, "
          f"debt {total}, uncovered {len(red)}, stale {len(stale)}{' (strict)' if args.strict else ''}")
    return rc


if __name__ == '__main__':
    sys.exit(main())
