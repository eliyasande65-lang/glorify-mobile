# GLORIFY Mobile

3D model studio and game simulator for Android, written in Python with Kivy.
Build scenes on your phone, simulate them, and export `.glb` models or a whole game project.

## Using the app
- **Select**: touch any object to select it (also from the **Objects** tab list).
- **Drag and drop**: with the **Move** tool, drag an object and it follows your finger on the ground; dragging empty space orbits. Drag a tile from **Shapes** onto the 3D view to drop a new object exactly there.
- **Tools**: Orbit, Move, Lift, Spin, Size. Two fingers pinch-zoom and pan.
- **Shapes** (15): Cube, Sphere, Cylinder, Cone, Pyramid, Torus, Plane, Capsule, Dome, Wedge, Stairs, Hex Prism, Roof Prism, Gem, Pipe. **Presets**: Tree, House, Car, Tower, Snowman, Table (added as groups).
- **Xform**: step position, rotation, size per axis. **Pierce** makes a hole through a Cube, Cylinder, Hex Prism or Pipe, with adjustable size and direction.
- **Edit**: undo/redo, duplicate, delete, hide, focus, and **Grouping** (Pick multiple, Group, Ungroup). Dragging a group moves all its parts.
- **Look**: colours, metal, roughness, wireframe, grid.
- **Sim**: static/dynamic bodies, player, keyframes with A/B/auto triggers. Play: D-pad moves the player, Jump jumps.
- **File**: Export GLB, **Export game** (project zip a GitHub Actions workflow turns into an APK), **Import GLB**, **Assist** (design checks and one-tap fixes), save/load. The scene autosaves.

## Files
- `engine.py` - pure-Python 3D engine (meshes, camera, lighting, picking, physics, GLB import/export, assist)
- `mobile_main.py` - Kivy interface with raised 3D buttons
- `exporter.py` - builds the game project zip
- `assets/` - icon, adaptive icon layers, splash, logo

## Build the APK
1. Upload this folder to a GitHub repository (branch `main`).
2. Open **Actions**, run **Build GLORIFY Android APK** (or push a change).
3. Download the `GLORIFY-Android-APK` artifact. The first build takes about 20 to 40 minutes.

## Run on a computer
    pip install kivy==2.3.0
    python main.py
