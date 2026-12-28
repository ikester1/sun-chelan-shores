"""Fill the freshwater equipment fields in a review copy of the Writer source."""

from configparser import ConfigParser, Error
from xml.dom import minidom
from zipfile import ZipFile

EQUIPMENT = "freshwater/equipment.ini"
MODELS = "freshwater-equipment-models"
SPECS = "freshwater-equipment-specs"
MODEL_PLACEHOLDER = "[PLACEHOLDER: Add nameplates]"
SPEC_PLACEHOLDER = "[PLACEHOLDER: Add HP, voltage, phase, GPM and disconnect ID]"


def field_values(path):
    config = ConfigParser(interpolation=None)
    try:
        with path.open(encoding="utf-8-sig") as stream:
            config.read_file(stream)
        pump = config["well_pump"]
        well = config["well"] if config.has_section("well") else {}
        tanks = config["pressure_tanks"]
        controller = config["controller"]
        count = tanks["count"]
        if count and (not count.isascii() or not count.isdecimal() or int(count) < 1):
            raise ValueError("pressure_tanks count must be a positive whole number or blank")
        values = (
            ("Pump", " ".join(filter(None, [pump["manufacturer"], pump["model"]]))),
            ("Tanks", " ".join(filter(None, [tanks["manufacturer"], tanks["models"]]))),
            (
                "Controller",
                " ".join(filter(None, [controller["manufacturer"], controller["model"]])),
            ),
        )
        voltage = pump["voltage"]
        if voltage and all(part.isdecimal() for part in voltage.split(".")):
            voltage += " V"
        ratings = (
            f"{pump['hp']} hp" if pump["hp"] else "",
            voltage,
            f"{pump['phase']}-phase" if pump["phase"] else "",
            f"{pump['gpm']} gpm" if pump["gpm"] else "",
            f"Disconnect {pump['disconnect_id']}" if pump["disconnect_id"] else "",
            f"{int(count)} pressure {'tank' if int(count) == 1 else 'tanks'}" if count else "",
        )
        models = " | ".join(f"{label} {value}" for label, value in values if value)
        well_labels = (
            ("inside_diameter", "Well inside diameter"),
            ("well_depth", "Finished depth"),
            ("reported_depth", "Reported depth"),
            ("water_depth", "Water level"),
            ("drop_pipe_size", "Drop pipe"),
        )
        well_specs = [f"{label} {well[key]}" for key, label in well_labels if well.get(key)]
        specs = ", ".join(filter(None, (*ratings, *well_specs)))
        if any(value and not value.isprintable() for value in (models, specs)):
            raise ValueError("equipment details must fit on a single line per entry")
    except (Error, KeyError, OSError, ValueError) as exc:
        raise SystemExit(f"Cannot read freshwater equipment from {path}: {exc}") from exc
    return {MODELS: models or MODEL_PLACEHOLDER, SPECS: specs or SPEC_PLACEHOLDER}


def fill_equipment(source, destination, equipment):
    values = field_values(equipment)
    with ZipFile(source) as template, ZipFile(destination, "w") as output:
        for item in template.infolist():
            data = template.read(item)
            if item.filename == "content.xml":
                with minidom.parseString(data) as document:
                    for name, value in values.items():
                        declaration, field = [
                            [
                                node
                                for node in document.getElementsByTagName(tag)
                                if node.getAttribute("text:name") == name
                            ]
                            for tag in ("text:user-field-decl", "text:user-field-get")
                        ]
                        if len(declaration) != 1 or len(field) != 1:
                            raise SystemExit(f"{source}: missing or duplicate Writer field {name}")
                        declaration[0].setAttribute("office:string-value", value)
                        field = field[0]
                        while field.firstChild:
                            field.removeChild(field.firstChild)
                        field.appendChild(document.createTextNode(value))
                    data = document.toxml(encoding="utf-8")
            output.writestr(item, data)
