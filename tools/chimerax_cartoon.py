"""Run inside UCSF ChimeraX (started by fetch_structures.py): save cartoon meshes.

    ChimeraX --nogui --exit --script "chimerax_cartoon.py jobs.json"

Each job names an mmCIF file, a colour per chain, the smoothness, and an output file.
The output holds two uint32 counts (vertices, triangles), then float32 positions,
float32 normals, uint8 RGB colours and uint32 triangle indices.
DNA and RNA bases are drawn here as short rungs from the sugar to the base.
"""
import json
import sys

import numpy
from chimerax.atomic import AtomicStructure
from chimerax.core.commands import run

RUNG_RADIUS, RUNG_SIDES = 0.45, 8


def rgb(colour):
    return [int(colour[i:i + 2], 16) for i in (1, 3, 5)]


def cylinder(start, end):
    """Open cylinder with a closed outer end, as (vertices, normals, triangles)."""
    axis = end - start
    axis /= numpy.linalg.norm(axis)
    side = numpy.cross(axis, (1, 0, 0) if abs(axis[0]) < 0.9 else (0, 1, 0))
    side /= numpy.linalg.norm(side)
    other = numpy.cross(axis, side)
    angles = numpy.linspace(0, 2 * numpy.pi, RUNG_SIDES, endpoint=False)
    ring = numpy.outer(numpy.cos(angles), side) + numpy.outer(numpy.sin(angles), other)
    vertices = numpy.concatenate([start + RUNG_RADIUS * ring, end + RUNG_RADIUS * ring,
                                  end + RUNG_RADIUS * ring, [end]])
    normals = numpy.concatenate([ring, ring, numpy.tile(axis, (RUNG_SIDES + 1, 1))])
    triangles = []
    for i in range(RUNG_SIDES):
        j = (i + 1) % RUNG_SIDES
        triangles += [(i, j, RUNG_SIDES + j), (i, RUNG_SIDES + j, RUNG_SIDES + i),
                      (2 * RUNG_SIDES + i, 2 * RUNG_SIDES + j, 3 * RUNG_SIDES)]
    return vertices, normals, numpy.array(triangles)


def ribbon_drawings(drawing):
    if drawing.name == "ribbons" and drawing.triangles is not None:
        yield drawing
    for child in drawing.child_drawings():
        yield from ribbon_drawings(child)


def export(session, job):
    run(session, "close session")
    run(session, 'open "%s"' % job["cif"])
    model = next(m for m in session.models if isinstance(m, AtomicStructure))
    run(session, "hide atoms")
    run(session, "show cartoons")
    run(session, "cartoon style sides %d divisions %d" % (job["sides"], job["divisions"]))
    for residue in model.residues:
        residue.ribbon_color = rgb(job["colours"].get(residue.chain_id, job["other"])) + [255]
    model.update_graphics_if_needed()

    parts = []  # (vertices, normals, colours, triangles)
    for drawing in ribbon_drawings(model):
        place = drawing.scene_position
        colours = drawing.vertex_colors
        if colours is None:
            colours = numpy.tile(drawing.color, (len(drawing.vertices), 1))
        triangles = drawing.triangles
        if drawing.triangle_mask is not None:
            triangles = triangles[drawing.triangle_mask]
        parts.append((place.transform_points(drawing.vertices), place.transform_vectors(drawing.normals),
                      colours[:, :3], triangles))
    if not parts:
        raise SystemExit("no cartoon was drawn for " + job["cif"])

    for residue in model.residues:
        atoms = {a.name: a for a in residue.atoms}
        if "C1'" not in atoms:
            continue
        sugar = atoms.get("C4'") or atoms["C1'"]
        # N1 is the far end of a purine ring, N3 of a pyrimidine ring.
        tip = atoms.get("N1") if "N9" in atoms else atoms.get("N3")
        if tip is None:
            continue
        v, n, t = cylinder(numpy.array(sugar.scene_coord), numpy.array(tip.scene_coord))
        parts.append((v, n, numpy.tile(rgb(job["colours"].get(residue.chain_id, job["other"])), (len(v), 1)), t))

    offsets = numpy.cumsum([0] + [len(p[0]) for p in parts])
    vertices = numpy.concatenate([p[0] for p in parts]).astype("<f4")
    normals = numpy.concatenate([p[1] for p in parts]).astype("<f4")
    colours = numpy.concatenate([p[2] for p in parts]).astype(numpy.uint8)
    triangles = numpy.concatenate([p[3] + start for p, start in zip(parts, offsets)]).astype("<u4")
    with open(job["out"], "wb") as handle:
        numpy.array([len(vertices), len(triangles)], dtype="<u4").tofile(handle)
        for array in (vertices, normals, colours, triangles):
            handle.write(array.tobytes())


with open(sys.argv[1], encoding="utf-8") as handle:
    for job in json.load(handle):
        export(session, job)  # noqa: F821  (ChimeraX provides `session`)
        print("cartoon written:", job["out"])
