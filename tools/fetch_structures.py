#!/usr/bin/env python3
"""Draw the structures listed in data/structures.json as cartoons for the site.

For each PDB entry this writes
  assets/structures/<ID>.webp  still picture
and for the home page ("use": "hero") entry also
  assets/structures/<ID>.bin   mesh for the rotating viewer

Needs UCSF ChimeraX (cartoon geometry) and Google Chrome (renders the stills with
the same code as the website). Set CHIMERAX or CHROME if they are installed in
unusual places. Run locally after adding an entry; the results are committed, so
building the site needs neither program and never contacts RCSB.
Python 3.9 standard library only.
"""
import base64
import glob
import json
import math
import os
import re
import shlex
import struct
import subprocess
import sys
import urllib.request
from array import array
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "structures"
WORK = ROOT / "_source"
# Colour per molecule: proteins take these in turn, nucleic acids are pale grey.
PROTEIN = ["#5266eb", "#9cb4e8", "#c8a8f0", "#6fcfd0", "#e79ac4", "#f0c58c", "#7f8cf5", "#a9d9b4"]
NUCLEIC = "#c3c3cc"
# (cross-section sides, divisions per residue): the downloaded hero mesh is kept lighter.
SMOOTH_STILL, SMOOTH_HERO = (12, 6), (8, 4)
CHUNK = 65000  # vertices per piece, so triangle indices fit in 16 bits


def atom_rows(text):
    """Yield one dict per row of the _atom_site loop of an mmCIF file."""
    columns = []
    for line in text.splitlines():
        if line.startswith("_atom_site."):
            columns.append(line.split(".")[1].strip())
        elif columns:
            if line.startswith(("#", "loop_", "_")):
                return
            values = shlex.split(line) if '"' in line or "'" in line else line.split()
            yield dict(zip(columns, values))


def backbone(text):
    """C-alpha and phosphate atoms as (entity, kind, chain id, author chain id, xyz)."""
    out = []
    for row in atom_rows(text):
        atom, element = row["label_atom_id"], row["type_symbol"]
        if atom == "CA" and element == "C":
            kind = "p"
        elif atom == "P" and element == "P" and row["group_PDB"] == "ATOM":
            kind = "n"
        else:
            continue
        point = tuple(float(row["Cartn_" + axis]) for axis in "xyz")
        out.append((row["label_entity_id"], kind, row["label_asym_id"], row["auth_asym_id"], point))
    # A lone atom is a ligand that happens to use the name CA, not a chain.
    lengths = {}
    for atom in out:
        lengths[atom[2]] = lengths.get(atom[2], 0) + 1
    out = [atom for atom in out if lengths[atom[2]] > 1]
    if not out:
        raise SystemExit("no backbone atoms found")
    return out


def chain_colours(atoms):
    """Colour for each author chain id.

    A homo-oligomer (one molecule making up most of the protein) is coloured chain by
    chain so the subunits show; otherwise each molecule gets its own colour.
    """
    sizes = {}
    for entity, kind, _, _, _ in atoms:
        if kind == "p":
            sizes[entity] = sizes.get(entity, 0) + 1
    dominant = next((e for e, n in sizes.items() if n > 0.8 * sum(sizes.values())), None)
    groups, chains, proteins = {}, {}, 0
    for entity, kind, asym, author, _ in atoms:
        group = asym if entity == dominant else entity
        if group not in groups:
            if kind == "n":
                groups[group] = NUCLEIC
            else:
                groups[group] = PROTEIN[proteins % len(PROTEIN)]
                proteins += 1
        chains[author] = groups[group]
    return chains


def principal_axes(points):
    """Eigenvectors of the coordinate covariance, widest spread first (Jacobi method)."""
    a = [[sum(p[i] * p[j] for p in points) / len(points) for j in range(3)] for i in range(3)]
    v = [[float(i == j) for j in range(3)] for i in range(3)]
    for _ in range(60):
        p, q = max(((0, 1), (0, 2), (1, 2)), key=lambda ij: abs(a[ij[0]][ij[1]]))
        if abs(a[p][q]) < 1e-9:
            break
        angle = 0.5 * math.atan2(2 * a[p][q], a[q][q] - a[p][p])
        c, s = math.cos(angle), math.sin(angle)
        for m in (a, v):
            for k in range(3):
                mp, mq = m[k][p], m[k][q]
                m[k][p], m[k][q] = c * mp - s * mq, s * mp + c * mq
        for k in range(3):
            ap, aq = a[p][k], a[q][k]
            a[p][k], a[q][k] = c * ap - s * aq, s * ap + c * aq
    order = sorted(range(3), key=lambda i: -a[i][i])
    return [[v[k][i] for k in range(3)] for i in order]


def view_axes(atoms):
    """Screen right, up and toward-viewer directions: widest spread lies flat."""
    points = [a[4] for a in atoms]
    centre = [sum(p[i] for p in points) / len(points) for i in range(3)]
    axes = principal_axes([[p[i] - centre[i] for i in range(3)] for p in points])
    # Keep a right-handed frame so the molecule is not mirrored.
    x, y = axes[0], axes[1]
    z = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]]
    return x, y, z


def read_raw(path):
    """Read the file written by chimerax_cartoon.py."""
    data = path.read_bytes()
    nv, nt = struct.unpack_from("<2I", data)
    offset = 8
    out = []
    for code, count in (("f", 3 * nv), ("f", 3 * nv), ("B", 3 * nv), ("I", 3 * nt)):
        values = array(code)
        values.frombytes(data[offset:offset + count * values.itemsize])
        if sys.byteorder == "big":
            values.byteswap()
        offset += count * values.itemsize
        out.append(values)
    return out


def pack(raw, axes):
    """Turn a raw mesh to face the viewer and pack it for assets/js/mol.js.

    Layout, little-endian: "MOL1", uint32 pieces, float32 unit (angstrom per position
    step), float32 largest |x|, |y|, |z| and horizontal radius. Each piece: uint32
    vertex and index counts, int16 positions, int8 normals, uint8 colours, uint16
    indices, each block padded to 4 bytes.
    """
    positions, normals, colours, triangles = raw

    def turn(values):
        out = []
        for i in range(0, len(values), 3):
            p = values[i:i + 3]
            out.append([p[0] * a[0] + p[1] * a[1] + p[2] * a[2] for a in axes])
        return out

    points, directions = turn(positions), turn(normals)
    middle = [(max(p[i] for p in points) + min(p[i] for p in points)) / 2 for i in range(3)]
    points = [[p[i] - middle[i] for i in range(3)] for p in points]
    extent = [max(abs(p[i]) for p in points) for i in range(3)]
    radius = max(math.hypot(p[0], p[2]) for p in points)
    unit = max(extent) / 32000

    pieces, local, indices = [], {}, []
    for i in range(0, len(triangles), 3):
        if len(local) > CHUNK - 3:
            pieces.append((list(local), indices))
            local, indices = {}, []
        indices.extend(local.setdefault(v, len(local)) for v in triangles[i:i + 3])
    pieces.append((list(local), indices))

    def block(code, values):
        data = array(code, values)
        if sys.byteorder == "big":
            data.byteswap()
        data = data.tobytes()
        return data + b"\0" * (-len(data) % 4)

    out = [b"MOL1", struct.pack("<I5f", len(pieces), unit, *extent, radius)]
    for vertices, indices in pieces:
        out.append(struct.pack("<2I", len(vertices), len(indices)))
        out.append(block("h", (round(c / unit) for v in vertices for c in points[v])))
        out.append(block("b", (max(-127, min(127, round(c * 127))) for v in vertices for c in directions[v])))
        out.append(block("B", (c for v in vertices for c in colours[3 * v:3 * v + 3])))
        out.append(block("H", indices))
    return b"".join(out)


def find(variable, patterns):
    if os.environ.get(variable):
        return os.environ[variable]
    found = sorted((path for pattern in patterns for path in glob.glob(pattern)),
                   key=lambda p: [int(n) for n in re.findall(r"\d+", p)])
    if not found:
        raise SystemExit("%s not found; set the %s environment variable to its program file" % (variable, variable))
    return found[-1]


def still(chrome, mesh, fit, target):
    """Render a mesh in headless Chrome with the website's own drawing code."""
    script = (ROOT / "assets" / "js" / "mol.js").read_text(encoding="utf-8")
    page = WORK / "render.html"
    page.write_text("""<!doctype html><meta charset="utf-8"><canvas id="big" width="1600" height="1600"></canvas>
<pre id="out"></pre><script>%s</script><script>
var bytes = Uint8Array.from(atob("%s"), function (c) { return c.charCodeAt(0); });
var big = document.getElementById("big");
var molecule = window.createMolecule(big, bytes.buffer, true);
molecule.draw(0, "%s");
var small = document.createElement("canvas");
small.width = small.height = 800;
var context = small.getContext("2d");
context.imageSmoothingQuality = "high";
context.drawImage(big, 0, 0, 800, 800);
document.getElementById("out").textContent = small.toDataURL("image/webp", 0.9);
</script>""" % (script, base64.b64encode(mesh).decode(), fit), encoding="utf-8")
    result = subprocess.run([chrome, "--headless=new", "--enable-unsafe-swiftshader", "--virtual-time-budget=20000",
                             "--dump-dom", page.as_uri()], capture_output=True, text=True, timeout=300)
    found = re.search(r'data:image/webp;base64,([A-Za-z0-9+/=]+)', result.stdout)
    if not found:
        raise SystemExit("Chrome could not draw %s:\n%s" % (target.name, result.stderr[-2000:]))
    target.write_bytes(base64.b64decode(found.group(1)))


def main():
    chimerax = find("CHIMERAX", ["/Applications/ChimeraX*.app/Contents/MacOS/ChimeraX", "/usr/bin/chimerax"])
    chrome = find("CHROME", ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome"])
    OUT.mkdir(parents=True, exist_ok=True)
    for folder in ("cif", "mesh"):
        (WORK / folder).mkdir(parents=True, exist_ok=True)
    entries = json.loads((ROOT / "data" / "structures.json").read_text(encoding="utf-8"))

    jobs, views = [], {}
    for entry in entries:
        ident = entry["pdb"]
        cif = WORK / "cif" / (ident + ".cif")
        if not cif.exists():
            url = "https://files.rcsb.org/download/%s-assembly1.cif" % ident
            with urllib.request.urlopen(url, timeout=120) as response:
                cif.write_bytes(response.read())
        atoms = backbone(cif.read_text(encoding="utf-8"))
        views[ident] = view_axes(atoms)
        kinds = [("still", SMOOTH_STILL)] + ([("hero", SMOOTH_HERO)] if entry["use"] == "hero" else [])
        for kind, (sides, divisions) in kinds:
            jobs.append({"cif": str(cif), "colours": chain_colours(atoms), "other": NUCLEIC,
                         "sides": sides, "divisions": divisions,
                         "out": str(WORK / "mesh" / ("%s.%s.raw" % (ident, kind)))})
    for job in jobs:
        Path(job["out"]).unlink(missing_ok=True)
    job_file = WORK / "mesh" / "jobs.json"
    job_file.write_text(json.dumps(jobs), encoding="utf-8")
    script = ROOT / "tools" / "chimerax_cartoon.py"
    result = subprocess.run([chimerax, "--nogui", "--exit", "--script",
                             "%s %s" % (shlex.quote(str(script)), shlex.quote(str(job_file)))],
                            capture_output=True, text=True, timeout=900)
    if not all(Path(job["out"]).exists() for job in jobs):
        raise SystemExit("ChimeraX failed:\n" + (result.stdout + result.stderr)[-3000:])

    for entry in entries:
        ident, hero = entry["pdb"], entry["use"] == "hero"
        mesh = pack(read_raw(WORK / "mesh" / (ident + ".still.raw")), views[ident])
        if hero:
            light = pack(read_raw(WORK / "mesh" / (ident + ".hero.raw")), views[ident])
            (OUT / (ident + ".bin")).write_bytes(light)
            mesh = light  # the still must match the first frame of the viewer
        still(chrome, mesh, "spin" if hero else "still", OUT / (ident + ".webp"))
        print(ident, "picture %d kB" % ((OUT / (ident + ".webp")).stat().st_size // 1000),
              "mesh %d kB" % (len(light) // 1000) if hero else "")


if __name__ == "__main__":
    main()
