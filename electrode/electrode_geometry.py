"""Geometric contract for the 4 x 16 illustrative electrode asset."""
from dataclasses import dataclass, asdict
from math import isfinite

WORLD_PER_MM = 0.1


@dataclass(frozen=True)
class ForkSpec:
    shanks: int = 4
    contacts_per_shank: int = 16
    contact_diameter_um: float = 30.0
    contact_spacing_um: float = 45.0
    spacing_reference: str = "CENTER"
    shank_length_mm: float = 4.0
    shank_width_um: float = 80.0
    shank_thickness_um: float = 20.0
    shank_pitch_um: float = 250.0
    tip_length_um: float = 150.0
    first_contact_from_tip_um: float = 200.0
    contact_height_um: float = 2.0
    bridge_height_um: float = 150.0

    @property
    def pitch_um(self):
        return self.contact_spacing_um + (self.contact_diameter_um if self.spacing_reference == "EDGE" else 0)

    @property
    def recording_span_um(self):
        return (self.contacts_per_shank - 1) * self.pitch_um + self.contact_diameter_um

    def validate(self):
        if type(self.shanks) is not int or not 1 <= self.shanks <= 32:
            raise ValueError("shanks must be an integer in 1..32")
        if type(self.contacts_per_shank) is not int or not 1 <= self.contacts_per_shank <= 256:
            raise ValueError("contacts_per_shank must be an integer in 1..256")
        for name, value in asdict(self).items():
            if name in {"shanks", "contacts_per_shank", "spacing_reference"}:
                continue
            if not isfinite(value) or value <= 0:
                raise ValueError(name + " must be finite and positive")
        if self.spacing_reference not in {"CENTER", "EDGE"}:
            raise ValueError("spacing_reference must be CENTER or EDGE")
        if self.pitch_um < self.contact_diameter_um:
            raise ValueError("Contacts overlap: increase centre pitch or use EDGE spacing")
        if self.shank_width_um < self.contact_diameter_um:
            raise ValueError("Contact is wider than the shank")
        if self.shank_pitch_um <= self.shank_width_um:
            raise ValueError("Shanks overlap")
        radius = self.contact_diameter_um / 2
        if self.first_contact_from_tip_um - radius < self.tip_length_um:
            raise ValueError("First contact overlaps the tapered tip")
        furthest = self.first_contact_from_tip_um + (self.contacts_per_shank - 1) * self.pitch_um + radius
        if furthest >= self.shank_length_mm * 1000:
            raise ValueError("Contacts extend beyond the shank root")
        return self


def shank_centres_mm(spec):
    spec.validate()
    return [(i - (spec.shanks - 1) / 2) * spec.shank_pitch_um / 1000 for i in range(spec.shanks)]


def contacts_mm(spec):
    result = []
    for shank, x in enumerate(shank_centres_mm(spec), 1):
        for contact in range(spec.contacts_per_shank):
            z = -spec.shank_length_mm + (spec.first_contact_from_tip_um + contact * spec.pitch_um) / 1000
            y = -(spec.shank_thickness_um + spec.contact_height_um) / 2000
            result.append({"id": f"S{shank}-C{contact + 1:02d}", "shank": shank,
                "contact": contact + 1, "local_mm": [x, y, z]})
    return result


def shank_prism_mm(spec, x):
    """Closed pentagonal prism with a flat substrate and tapered point."""
    spec.validate()
    half = spec.shank_width_um / 2000
    depth = spec.shank_thickness_um / 2000
    length = spec.shank_length_mm
    taper = spec.tip_length_um / 1000
    outline = [(x - half, 0), (x - half, -length + taper), (x, -length),
               (x + half, -length + taper), (x + half, 0)]
    vertices = [(xx, yy, zz) for yy in (-depth, depth) for xx, zz in outline]
    faces = [tuple(reversed(range(5))), tuple(range(5, 10))]
    faces += [(i, (i + 1) % 5, (i + 1) % 5 + 5, i + 5) for i in range(5)]
    return vertices, faces


def anchors_mm(spec):
    points = contacts_mm(spec)
    return {"EntryAnchor": (0, 0, 0), "TipCenter": (0, 0, -spec.shank_length_mm),
            "RecordingCenter": (0, 0, sum(c["local_mm"][2] for c in points) / len(points))}
