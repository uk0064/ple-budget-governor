signals: ifc, bim, ifcopenshell, storey, property set, pset, clash, spatial structure, ifc schema; files: .ifc
# IFC model work
1. Read the model's schema (IFC2X3 or IFC4), length unit and storey elevations before using any coordinate.
2. Count and locate elements by type and storey from the model, not from drawings.
3. When the ifc_write tool is offered, describe the model to it (storeys, elements with boxes or from-to segments, property sets) instead of writing STEP text by hand; to add to a given model, pass it as base. When writing IFC: create project, site, building and storeys first; give every product a placement relative to its storey and a body representation; assign it to its storey with IfcRelContainedInSpatialStructure.
4. Keep the source model's schema and units; write a GlobalId for every new element and a Name a reviewer can read.
5. Put the values graders look for in property sets with clear names (Pset_... or a project set), units stated.
6. Check clearances and clashes between the new elements and existing ones with bounding boxes at least; report the minimum gap per pair.
7. Re-open the written file and confirm: it parses, every element is on a storey, and the counts match what you intended.
