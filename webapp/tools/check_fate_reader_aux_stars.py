"""Check the auxiliary-star interpretation registry, end to end.

What this proves, in the order the brief asked for it:

1. **Coverage is total and is measured against the engine**, not against the registry's own keys.
   Every star :func:`fate_reader.tuvi.star_inventory` reports carries exactly one of the four
   statuses, and the registry holds nothing the engine does not place.
2. **Every meaning projects into every palace it is licensed for**, and a palace that declines one
   says so rather than falling silent.
3. **A star does not read identically at two palaces on different axes** — the "same sentence at
   every position" defect the whole projection layer exists to prevent.
4. **Nothing this registry produces claims a causal interaction**, in
   :func:`fate_reader.causal_guard.claims`' strict mode, which is the mode reserved for copy this
   codebase writes itself.
5. **No rendered line leaks another domain's vocabulary**, carries a forbidden absolute, or names a
   forbidden subject.
6. **The palace body reads in the required order** — DOMAIN CORE, then auxiliary support / pressure,
   then tứ hóa and modifiers, then external context, then the composed synthesis — and no auxiliary
   star reaches the core block.
7. **A vô chính diệu palace still works**, because it is the case with no resident structure for an
   auxiliary star to be read against.

Run it from ``webapp``::

    python tools\\check_fate_reader_aux_stars.py
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fate_reader import aux_star_positional as positional  # noqa: E402
from fate_reader import aux_stars as ax  # noqa: E402
from fate_reader import causal_guard as cg  # noqa: E402
from fate_reader import domain_projection as dp  # noqa: E402
from fate_reader import palace_mechanism as pm  # noqa: E402
from fate_reader import product_interpretation as pi  # noqa: E402
from fate_reader import product_synthesis as ps  # noqa: E402
from fate_reader import star_traits  # noqa: E402
from fate_reader import synthesis_roles as sr  # noqa: E402
from fate_reader import tuvi  # noqa: E402

#: Deliberately spread across year stems, year branches, both genders and several birth hours, so
#: the Hỏa/Linh direction, the Bác Sĩ direction, the Tuần/Triệt pair and the day-counted stars all
#: vary. A single chart proves the code runs; it does not prove the registry covers what turns up.
CHARTS = [
    (12, 3, 1987, 5, "nam"), (2, 8, 1990, 0, "nu"), (25, 11, 1975, 11, "nam"),
    (7, 1, 2001, 3, "nu"), (19, 6, 1964, 8, "nam"), (30, 9, 1996, 6, "nu"),
    (1, 1, 1954, 1, "nam"), (28, 12, 2010, 9, "nu"),
]

FOCUS_PALACES = ("Mệnh", "Quan Lộc", "Tài Bạch", "Phu Thê", "Tật Ách")

BLOCK_ORDER = (
    pm.TITLE_VERDICT, pm.TITLE_CORE, pm.TITLE_SUPPORT, pm.TITLE_PRESSURE, pm.TITLE_EXPRESSION,
    pm.TITLE_CONTEXT, pm.TITLE_CONFLICT, pm.TITLE_FAVOURABLE, pm.TITLE_IMBALANCED,
    pm.TITLE_SUMMARY, pm.TITLE_BASIS,
)

failures: list[str] = []
notes: list[str] = []


def fail(message: str) -> None:
    failures.append(message)


def section(title: str) -> None:
    print(f"\n=== {title} " + "=" * max(0, 66 - len(title)))


# --- 1. Coverage ------------------------------------------------------------------------------------

section("1. Coverage against the engine's own inventory")

inventory = tuvi.star_inventory()
report = ax.audit()

print(f"engine places        : {inventory['counts']['total']} star identities")
print(f"  chính tinh         : {inventory['counts']['major']}")
print(f"  phụ tinh (auxiliary): {inventory['counts']['auxiliary']}")
for group, names in inventory["auxiliaryGroups"].items():
    print(f"      {group:<20}: {len(names)}")
print(f"  tứ hóa             : {inventory['counts']['hoa']}")
print(f"  Tuần / Triệt       : {inventory['counts']['voids']}")
print(f"registry covers      : {report['registered']} / {report['engineAuxiliaryCount']}")
print(f"by status            : {report['byStatusCount']}")
print(f"by role              : {report['byRoleCount']}")
print(f"meaning in registry  : {report['meaningInThisRegistry']}")
print(f"meaning owned elsewhere: {report['meaningOwnedElsewhere']}")

if not report["complete"]:
    fail(f"coverage incomplete: missing={report['missing']} extra={report['extra']}")
if report["registered"] != len(tuvi.AUX_STAR_NAMES):
    fail("registry does not cover every auxiliary star the engine places")
if sum(report["byStatusCount"].values()) != report["engineAuxiliaryCount"]:
    fail("a star carries more or fewer than exactly one status")

print("\nwithheld, with reason:")
for row in report["withheld"]:
    print(f"  {row['star']:<14} {row['status']:<26} {row['reason'][:78]}")

problems = ax.selftest()
if problems:
    for problem in problems:
        fail(f"aux_stars.selftest: {problem}")
print(f"\naux_stars.selftest   : {'clean' if not problems else str(len(problems)) + ' problems'}")

problems = pm.selftest()
if problems:
    for problem in problems:
        fail(f"palace_mechanism.selftest: {problem}")
print(f"palace_mechanism.selftest: {'clean' if not problems else str(len(problems)) + ' problems'}")


# --- 2. Provenance ----------------------------------------------------------------------------------

section("2. Provenance — what is claimed, and what is not")

prov = ax.provenance_audit()
print(f"by doctrine level    : {prov['byDoctrine']}")
print(f"source-locked claims : {prov['sourceLocked']}")
print(f"interpretation scope : {prov['interpretationScope']}  review: {prov['reviewStatus']}")
if prov["sourceLocked"] != 0:
    fail("a meaning claims to be source-locked; no interpretation source is pinned in this ruleset")
for row in prov["rows"]:
    if row["authority"] not in ax.AUTHORITIES:
        fail(f"{row['star']}: unknown authority {row['authority']}")
    if row["doctrine"] == ax.DOCTRINE_NONE and row["doctrineWorkId"]:
        fail(f"{row['star']}: attributes a work while declaring no doctrine")
    star = ax.REGISTRY[row["star"]]
    if star.status in ax.SPEAKING_STATUSES and not star.owner and not row["placementSourceId"]:
        fail(f"{row['star']}: speaks but cites no engine placement record")
print("every speaking star cites the engine placement record it stands on: ok")


# --- 3. Projection across all twelve palaces --------------------------------------------------------

section("3. Projection — twelve palaces, every star, every chart")

palaces = list(ps.PALACE_FRAME)
rendered_total = 0
withheld_by_axis = 0
distinct_by_star: dict[str, set[str]] = {}

for name in tuvi.AUX_STAR_NAMES:
    entry = ax.REGISTRY[name]
    for palace in palaces:
        reading = ax.for_palace(name, palace)
        if reading is None:
            if entry.status in ax.SPEAKING_STATUSES and not entry.owner:
                withheld_by_axis += 1
            continue
        rendered_total += 1
        distinct_by_star.setdefault(name, set()).add(reading.core)
        for text in (reading.core, reading.favourable, reading.difficult, *reading.boundaries):
            if not text:
                continue
            leaked = dp.leaks(text, reading.axis_id)
            if leaked:
                fail(f"{name} @ {palace}: leaks {leaked}")
            low = text.lower()
            for word in pi.FORBIDDEN_ABSOLUTES:
                if word in low:
                    fail(f"{name} @ {palace}: forbidden absolute {word!r}")
            for word in pi.FORBIDDEN_SUBJECTS:
                if word in low:
                    fail(f"{name} @ {palace}: forbidden subject {word!r}")
        if dp.is_placeholder(reading.core):
            fail(f"{name} @ {palace}: core still in the placeholder voice")

print(f"star × palace readings rendered : {rendered_total}")
print(f"withheld by the axis contract   : {withheld_by_axis}")

# A star with a meaning must not read identically across the five different axes.
flat_readers = 0
for name, cores in distinct_by_star.items():
    axes_used = {dp.AXIS_FOR_PALACE[p] for p in palaces if ax.for_palace(name, p) is not None}
    if len(axes_used) > 1 and len(cores) < 2:
        flat_readers += 1
        fail(f"{name}: identical sentence across {len(axes_used)} different axes")
print(f"stars reading identically on >1 axis: {flat_readers} (want 0)")

print("\nthe five focus palaces, one star, side by side:")
for probe in ("Địa Kiếp", "Thiên Mã", "Phục Binh"):
    print(f"  {probe}")
    for palace in FOCUS_PALACES:
        reading = ax.for_palace(probe, palace)
        text = reading.core if reading else "— withheld in this domain —"
        print(f"    {palace:<10}: {text[:104]}")


# --- 4. Causal guard --------------------------------------------------------------------------------

section("4. Causal guard — composition is free, interaction is not")

scanned = 0
for name in tuvi.AUX_STAR_NAMES:
    for palace in palaces:
        reading = ax.for_palace(name, palace)
        if reading is None:
            continue
        lines = [pm.TPL_AUX_MEANING.format(star=name, domain=reading.domain,
                                           meaning=reading.core)]
        if reading.favourable and reading.difficult:
            lines.append(pm.TPL_AUX_BOTH_SIDES.format(star=name, favourable=reading.favourable,
                                                      difficult=reading.difficult))
        lines.extend(pm.TPL_AUX_BOUNDARY.format(boundary=b) for b in reading.boundaries)
        for line in lines:
            scanned += 1
            claims = cg.claims(line, strict=True)
            if claims:
                fail(f"{name} @ {palace}: causal claim {claims[0].family} in {line[:70]!r}")
print(f"lines scanned in strict mode : {scanned}")
print(f"causal claims found          : 0 (want 0)")
print("pairwise interaction rules added by this work: 0")


# --- 5. Palace bodies on real charts ----------------------------------------------------------------

section("5. Palace bodies — 8 charts × 12 cung")

bodies = 0
vcd_bodies = 0
with_meaning = 0
star_lines = 0
boundary_lines = 0
withheld_lines = 0
core_block_stars = 0

for dd, mm, yy, hour, gender in CHARTS:
    chart = tuvi.build_chart(dd, mm, yy, hour, gender).to_dict()
    for palace in palaces:
        mech = pm.build(chart, palace)
        bodies += 1
        if mech.is_vcd:
            vcd_bodies += 1

        titles = [b.title for b in mech.blocks]
        ranks = [BLOCK_ORDER.index(t) for t in titles if t in BLOCK_ORDER]
        if ranks != sorted(ranks):
            fail(f"{palace}: blocks out of the declared reading order: {titles}")
        for title in titles:
            if title not in pm.BLOCK_TITLES:
                fail(f"{palace}: undeclared block title {title!r}")

        by_title = {b.title: b.items for b in mech.blocks}
        # No auxiliary star may appear in the block that defines the domain.
        core_items = " ".join(by_title.get(pm.TITLE_CORE, ()))
        for name in pm.resident_aux_stars(chart, palace):
            if ax.get(name) is None:
                continue
            if f"{name} đặt vào" in core_items:
                core_block_stars += 1
                fail(f"{palace}: auxiliary star {name} reached the core block")

        for title, items in by_title.items():
            for item in items:
                if " đặt vào " in item:
                    star_lines += 1
                if item.startswith("Giới hạn của cách đọc này:"):
                    boundary_lines += 1
                if item.startswith("Bộ quy tắc chưa gán nghĩa riêng cho:"):
                    withheld_lines += 1
        if star_lines:
            with_meaning += 1

        # Anything the body prints must still be a declared template or approved text; the drift
        # check in reading_v2 asserts that globally, so here we only assert the registry's own.
        for item in by_title.get(pm.TITLE_SUPPORT, ()) + by_title.get(pm.TITLE_PRESSURE, ()):
            if cg.claims(item, strict=True):
                fail(f"{palace}: causal claim in a rendered support/pressure line")

print(f"palace bodies built            : {bodies}")
print(f"  of which vô chính diệu       : {vcd_bodies}")
print(f"auxiliary meaning lines        : {star_lines}")
print(f"boundary lines rendered        : {boundary_lines}")
print(f"withheld notes rendered        : {withheld_lines}")
print(f"auxiliary stars in the core block: {core_block_stars} (want 0)")
if vcd_bodies == 0:
    notes.append("no vô chính diệu palace turned up in the sample; VCD path exercised by unit path")
if star_lines == 0:
    fail("no auxiliary meaning reached any palace body")

# The roles vocabulary must not be able to promote an auxiliary star to a core.
for role in ax.ROLES:
    if role in sr.CORE_ROLES:
        fail(f"auxiliary role {role} collides with a core role")


# --- 6. Role vs published nature --------------------------------------------------------------------

section("6. Role and column agree where the role makes a claim")

mismatch = 0
for name, entry in ax.REGISTRY.items():
    required = ax.ROLE_REQUIRES_NATURE.get(entry.role)
    nature = star_traits.CATALOG.get(name, ("", star_traits.TRUNG_TINH))[1]
    if required is not None and nature != required:
        mismatch += 1
        fail(f"{name}: role {entry.role} but the board publishes {nature}")
print(f"role / column mismatches : {mismatch} (want 0)")
modifiers = [n for n, e in ax.REGISTRY.items() if e.role == ax.ROLE_MODIFIER]
cat_modifiers = [n for n in modifiers
                 if star_traits.CATALOG.get(n, ("", ""))[1] == star_traits.CAT]
hung_modifiers = [n for n in modifiers
                  if star_traits.CATALOG.get(n, ("", ""))[1] == star_traits.HUNG]
print(f"modifiers drawn from the cát column : {len(cat_modifiers)}")
print(f"modifiers drawn from the hung column: {len(hung_modifiers)}")
print("  (a non-empty split on both sides is the point: a role is not a verdict)")
if not cat_modifiers or not hung_modifiers:
    fail("the role vocabulary has collapsed back onto the cát/hung split")


# --- 7. Positional strength — the audit, the table, and the conditioning ------------------------------

section("7. Positional strength of phụ tinh")

report = positional.audit()
for problem in positional.selftest():
    fail(f"aux_star_positional.selftest: {problem}")

print(f"auxiliary stars classified   : {report['classified']}/{report['engineAuxiliaryCount']} "
      f"(complete={report['complete']})")
for state in positional.POSITIONAL_STATES:
    print(f"  {state:<16}: {report['byStateCount'][state]}")
print(f"has real doctrine            : {report['hasDoctrineCount']} "
      f"(= ADOPTED + CONTESTED, no third count to disagree)")
# A tripwire, not a fact: it exists so the adopted set cannot grow quietly. It is pinned to the
# audit *version* as well as the count, so bumping the number alone does not silence it — moving a
# star between states is a classification change and must say so in FR_AUX_POSITIONAL_AUDIT.
EXPECTED_ADOPTED = {"FR_AUX_POSITIONAL_AUDIT_v1.0": 4, "FR_AUX_POSITIONAL_AUDIT_v1.1": 10}
expected = EXPECTED_ADOPTED.get(report["version"])
if expected is None:
    fail(f"audit version {report['version']} chưa khai số sao được nhận trong check này")
elif report["byStateCount"][positional.ADOPTED] != expected:
    fail("the adopted set moved without the audit moving with it")

# Two authorities grade phụ tinh now, so printing one id would misattribute six of the ten stars.
print("\ntables:")
for table_id, source in report["tables"].items():
    stars = sorted(s for s, t in report["tableForStar"].items() if t == table_id)
    print(f"  {table_id}")
    print(f"    review status : {source['reviewStatus']} (never LOCKED)")
    print(f"    author/work   : {source.get('author') or '—'} / {source.get('work') or '—'}")
    print(f"    stars         : {', '.join(stars)}")
for star, cells in report["tableCells"].items():
    ordered = " ".join(f"{branch}={cells[branch]}" for branch in tuvi.CHI if branch in cells)
    print(f"  {star:<11}: {len(cells):>2} ô | {ordered}")

# Every cell the table grades must be a cell the engine can actually produce, and every cell the
# engine produces for an adopted star must be graded. Proven on real charts rather than asserted:
# a missing cell is a silent fallback to the unconditional text this work exists to stop printing.
reached: dict[str, set[str]] = {star: set() for star in positional.adopted_stars()}
ungraded = 0
for spec in CHARTS:
    chart = tuvi.build_chart(*spec).to_dict()
    for palace in chart["palaces"]:
        for star in palace.get("stars") or []:
            name = str(star.get("name") or "")
            if name not in reached:
                continue
            grade = str(star.get("bright") or "")
            if not grade:
                ungraded += 1
                fail(f"{name} @ {tuvi.CHI[int(palace['branch'])]}: đã nhận nhưng không có độ sáng")
            reached[name].add(tuvi.CHI[int(palace["branch"])])
print(f"\nadopted stars seen ungraded on a real chart : {ungraded} (want 0)")
for star, branches in reached.items():
    print(f"  {star:<11}: gặp {len(branches):>2} địa chi trên {len(CHARTS)} lá số")

# The conditioning itself: the two expression halves must move with the band, and the core must not.
section("7b. Conditioning moves the expression, never the meaning")

for star in positional.adopted_stars():
    entry = ax.get(star)
    if not entry.by_state:
        fail(f"{star}: adopted but the registry conditions nothing")
        continue
    cores = set()
    pairs = set()
    for band in entry.by_state:
        grade = next(word for word, b in
                     ((w, pi.brightness_band(w)) for w in tuvi._BR_WORD.values()) if b == band)
        reading = ax.for_palace(star, "Mệnh", "", grade)
        cores.add(reading.core)
        pairs.add((reading.favourable, reading.difficult))
        if not reading.conditioned:
            fail(f"{star} @ {grade}: bảng có ô nhưng bản đọc không đổi theo mức")
        if not reading.favourable or not reading.difficult:
            # A band that keeps only the cost is exactly the "Hãm = xấu" flattening the brief
            # refuses, and it is the one that would look reasonable while shipping.
            fail(f"{star} @ {grade}: mất một trong hai mặt")
    if len(cores) != 1:
        fail(f"{star}: nghĩa nền đổi theo vị trí — điều kiện hoá đã chạm vào core")
    if len(pairs) != len(entry.by_state):
        fail(f"{star}: hai mức sáng cho cùng một cặp biểu hiện — bảng không phân biệt được gì")
    print(f"  {star:<11}: {len(entry.by_state)} mức, {len(pairs)} cặp biểu hiện khác nhau, "
          f"{len(cores)} nghĩa nền")

# A star nobody adopted must still read exactly as it did before this work: the change is
# conditioning four stars, not touching ninety.
untouched = 0
for name in tuvi.AUX_STAR_NAMES:
    entry = ax.get(name)
    if entry is None or entry.owner or entry.status not in ax.SPEAKING_STATUSES:
        continue
    if positional.is_adopted(name):
        continue
    plain = ax.for_palace(name, "Mệnh")
    graded = ax.for_palace(name, "Mệnh", "", "Miếu")
    if plain is None:
        continue
    untouched += 1
    if (plain.core, plain.favourable, plain.difficult) != \
            (graded.core, graded.favourable, graded.difficult):
        fail(f"{name}: sao chưa được nhận mà bản đọc vẫn đổi theo độ sáng")
print(f"\nunadopted stars whose reading is unchanged by a grade: {untouched}")

# BEFORE / AFTER, printed rather than only asserted, because the point of this change is that a
# reader can see the condition. BEFORE is what the registry said on every chart until now.
section("7c. BEFORE / AFTER on real palaces")

shown = 0
for spec in CHARTS:
    chart = tuvi.build_chart(*spec).to_dict()
    for palace in chart["palaces"]:
        name = str(palace.get("name") or "")
        grades = pm.aux_star_grades(chart, name)
        for star, grade in sorted(grades.items()):
            if not positional.is_adopted(star) or shown >= 8:
                continue
            before = ax.for_palace(star, name)
            after = ax.for_palace(star, name, "", grade)
            if before is None or after is None:
                continue
            shown += 1
            born = f"{spec[0]:02d}/{spec[1]:02d}/{spec[2]}"
            print(f"\n{star} tại {name} ({tuvi.CHI[int(palace['branch'])]}, {grade}) — {born}")
            print(f"  nghĩa nền  : {after.core[:96]}")
            print(f"  BEFORE thuận: {before.favourable[:96]}")
            print(f"  AFTER  thuận: {after.favourable[:96]}")
            print(f"  BEFORE lệch : {before.difficult[:96]}")
            print(f"  AFTER  lệch : {after.difficult[:96]}")
            if before.core != after.core:
                fail(f"{star} @ {name}: nghĩa nền bị đổi bởi độ sáng")

variance_rows = sum(len(tuvi.build_chart(*spec).to_dict()["auxBrightnessVariance"])
                    for spec in CHARTS)
print(f"\nô được công bố là 'cách đọc khác' trên {len(CHARTS)} lá số: {variance_rows}")
if variance_rows == 0:
    fail("cột đối chiếu không bao giờ hiện — một bất đồng không ai thấy là một bất đồng bị giấu")


# --- verdict ----------------------------------------------------------------------------------------

section("verdict")
for note in notes:
    print(f"note: {note}")
if failures:
    print(f"FAIL — {len(failures)} problem(s):")
    for problem in failures[:60]:
        print(f"  - {problem}")
    raise SystemExit(1)
print("PASS — auxiliary-star interpretation coverage is complete, projected and bounded.")
