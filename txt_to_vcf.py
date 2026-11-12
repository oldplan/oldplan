#!/usr/bin/env python3
"""Convert a TXT list of contacts into a VCF (vCard 3.0) file.

Accepted line formats (blank lines and lines starting with # are skipped):
    +15551234567                 -> name is auto-generated (prefix + number)
    John Doe, +15551234567
    John Doe: +15551234567
    John Doe | +15551234567
    John Doe<TAB>+15551234567
    +15551234567, John Doe       (number first also works)

Examples:
    python txt_to_vcf.py contacts.txt
    python txt_to_vcf.py contacts.txt -o out.vcf --prefix Client --country-code 91
    python txt_to_vcf.py contacts.txt --split 100     # out_1.vcf, out_2.vcf, ...
"""
import argparse
import re
import sys
from pathlib import Path

SEPARATORS = re.compile(r"\s*[,;:|\t]\s*")
PHONE_CHARS = re.compile(r"^[+\d][\d\s\-().]{4,}$")


def normalize_phone(raw, country_code=None):
    raw = raw.strip()
    plus = raw.startswith("+")
    digits = re.sub(r"\D", "", raw)
    if not digits:
        return None
    if plus:
        return "+" + digits
    if country_code:
        cc = country_code.lstrip("+")
        digits = digits.lstrip("0") if not digits.startswith(cc) else digits
        if not digits.startswith(cc):
            digits = cc + digits
        return "+" + digits
    return digits


def parse_line(line):
    """Return (name or None, phone) or None if no phone found."""
    parts = [p for p in SEPARATORS.split(line.strip(), maxsplit=1) if p]
    if len(parts) == 1:
        return (None, parts[0]) if PHONE_CHARS.match(parts[0]) else None
    a, b = parts
    if PHONE_CHARS.match(b):
        return a, b
    if PHONE_CHARS.match(a):
        return b, a
    return None


def escape(value):
    return (value.replace("\\", "\\\\").replace(",", "\\,")
                 .replace(";", "\\;").replace("\n", "\\n"))


def make_vcard(name, phone):
    n = escape(name)
    return ("BEGIN:VCARD\r\n"
            "VERSION:3.0\r\n"
            f"FN:{n}\r\n"
            f"N:{n};;;;\r\n"
            f"TEL;TYPE=CELL:{phone}\r\n"
            "END:VCARD\r\n")


def read_contacts(path, prefix, start, country_code, dedupe):
    contacts, seen, skipped = [], set(), []
    counter = start
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    for lineno, line in enumerate(text.splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parsed = parse_line(line)
        phone = normalize_phone(parsed[1], country_code) if parsed else None
        if not phone:
            skipped.append((lineno, line.strip()))
            continue
        if dedupe and phone in seen:
            continue
        seen.add(phone)
        name = parsed[0]
        if not name:
            name = f"{prefix} {counter}" if prefix else phone
            counter += 1
        contacts.append((name, phone))
    return contacts, skipped


def write_vcf(contacts, output, split):
    output = Path(output)
    if not split or split >= len(contacts):
        chunks = [(output, contacts)]
    else:
        chunks = [
            (output.with_name(f"{output.stem}_{i // split + 1}{output.suffix}"),
             contacts[i:i + split])
            for i in range(0, len(contacts), split)
        ]
    for path, chunk in chunks:
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.writelines(make_vcard(n, p) for n, p in chunk)
    return [p for p, _ in chunks]


def main():
    ap = argparse.ArgumentParser(description="Convert TXT contacts to VCF.")
    ap.add_argument("input", help="input .txt file")
    ap.add_argument("-o", "--output", help="output .vcf (default: <input>.vcf)")
    ap.add_argument("--prefix", default="Contact",
                    help='name prefix for number-only lines (default "Contact"; '
                         'use "" to use the number as the name)')
    ap.add_argument("--start", type=int, default=1, help="first auto-number (default 1)")
    ap.add_argument("--country-code", help="add this code to numbers without '+', e.g. 91")
    ap.add_argument("--split", type=int, help="max contacts per VCF file")
    ap.add_argument("--keep-duplicates", action="store_true", help="don't remove duplicate numbers")
    args = ap.parse_args()

    if not Path(args.input).is_file():
        sys.exit(f"Input file not found: {args.input}")
    output = args.output or str(Path(args.input).with_suffix(".vcf"))

    contacts, skipped = read_contacts(args.input, args.prefix, args.start,
                                      args.country_code, not args.keep_duplicates)
    if not contacts:
        sys.exit("No valid contacts found.")
    files = write_vcf(contacts, output, args.split)

    print(f"Converted {len(contacts)} contact(s) into {len(files)} file(s):")
    for f in files:
        print(f"  {f}")
    for lineno, line in skipped:
        print(f"  skipped line {lineno}: {line!r}", file=sys.stderr)


if __name__ == "__main__":
    main()
