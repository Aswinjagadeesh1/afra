import glob
import os

files = glob.glob('afra/*.py')
total_lines = 0
total_code_lines = 0

print(f"{'Module':<20} | {'Total Lines':<12} | {'SLOC (Code Lines)':<20}")
print('-' * 60)

for f in sorted(files):
    name = os.path.basename(f)
    with open(f, 'r', encoding='utf-8') as file:
        lines = file.readlines()
        tot = len(lines)
        code_count = 0
        in_docstring = False
        for l in lines:
            s = l.strip()
            if not s:
                continue
            if s.startswith('"""') or s.startswith("'''"):
                if s.count('"""') == 1 or s.count("'''") == 1:
                    in_docstring = not in_docstring
                continue
            if in_docstring:
                continue
            if s.startswith('#'):
                continue
            code_count += 1

        print(f"{name:<20} | {tot:<12} | {code_count:<20}")
        total_lines += tot
        total_code_lines += code_count

print('-' * 60)
print(f"{'TOTAL':<20} | {total_lines:<12} | {total_code_lines:<20}")
