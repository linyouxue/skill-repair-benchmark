# Minimal URDF schema

A minimal URDF for articulation-only tasks needs only link and joint definitions.

```xml
<?xml version="1.0"?>
<robot name="object">
  <link name="base">
    <visual>
      <geometry>
        <mesh filename="<mesh_dir>/base.obj" />
      </geometry>
    </visual>
  </link>

  <joint name="joint_key_r0_c0" type="prismatic">
    <parent link="base"/>
    <child link="key_r0_c0"/>
    <origin xyz="0 0 0" rpy="0 0 0" />
  </joint>
</robot>
```

## Guidelines
- Emit one `<link>` per named part and reference its OBJ file.
- Emit one `<joint>` per child link with `parent`, `child`, and `type`.
- Emit `<origin xyz="...">` on each joint = the child link's position relative
  to its parent frame, so relative placement survives. Omit with `--no-origin`
  only when placement is irrelevant.
- Use task-specified mesh paths (match the instruction). `--mesh-ext` and
  `--absolute-mesh-paths` adjust the filename form.
- Sort by name for deterministic output.

## Validity rules (parsers reject violations)
- Exactly **one** root link: a link that is never a `<child>`. If several parts
  have no in-scope parent, emit a synthetic `base_link` (with no `<visual>`,
  since it has no geometry) and joint every such part to it.
- Each link appears as `<child>` at most once; every `<parent>`/`<child>`
  reference names a declared `<link>`.
- Names must be XML-safe and unique.

## Checking before you finish
Parse the result and assert: one root, no duplicate children, all references
resolved. A quick structural check:

```python
import xml.etree.ElementTree as ET
r = ET.parse('out.urdf').getroot()
links = {l.get('name') for l in r.findall('link')}
kids = set()
for j in r.findall('joint'):
    p, c = j.find('parent').get('link'), j.find('child').get('link')
    assert p in links and c in links, (p, c)
    assert c not in kids, f'duplicate child {c}'
    kids.add(c)
assert len(links - kids) == 1, 'must have exactly one root'
```
