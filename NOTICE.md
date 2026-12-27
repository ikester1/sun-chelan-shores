# Copyright and source credits

Sun Chelan Shores maintains these records for the four households and the
people who service their shared water and septic systems. The [notebook](notebook/README.md)
explains what to print and which pages to lend during a service visit.

Copyright in original contributions remains with the respective rights
holders. The HOA has not granted a general open-source license for this
repository. For permission to reuse material beyond its intended HOA use,
contact the HOA or the relevant rights holder. Separate licenses and
public-domain status continue to apply to the materials below.

## Photographs and engineering records

- The HOA supplied the site photographs, including the drone view. The
  [photograph notes](septic/docs/images/homeowner/README.md) identify the
  sources and explain how to interpret the route and landmarks.
- The 2017 aerial is USDA National Agriculture Imagery Program photography
  provided through USGS The National Map. See the [imagery credits](septic/docs/images/homeowner/README.md#aerial-views)
  and [USDA public-domain statement](https://www.fpacbc.usda.gov/geospatial-services/customer-services).
- The HOA owns the [historical engineering documents](septic/docs/engineering/references/historical-system/README.md)
  it commissioned. Orenco drawings and documents appear with permission.
  The [service port illustration](septic/docs/images/references/README.md) is
  an original HOA drawing based on Advantech documentation.

## Design and software components

- Schematics and board designs use project-specific parts and KiCad library
  data. The [KiCad library license](https://www.kicad.org/libraries/license/)
  explains the design exception and the separate terms for distributing
  library collections.
- The monitor includes [tzdata](septic/targets/advantech/README.md) files.
  Keep the [copyright notice](septic/targets/advantech/zoneinfo/LICENSE)
  and [Apache License](septic/targets/advantech/zoneinfo/LICENSE_APACHE) with them.
- The [Windows simulator build](septic/targets/simulator/windows/README.md)
  bundles Python and tzdata with their respective license notices.
  [Dependency records](septic/targets/simulator/windows/dependencies.json)
  identify the versions and sources.

[Project overview](README.md) · [Maintainer instructions](docs/maintenance.md)
