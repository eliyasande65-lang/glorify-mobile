# GLORIFY Mobile

3D model studio and game simulator for Android, written in Python with Kivy.
Build 3D scenes on your phone, simulate them, and export standard `.glb` models.

## Using the app
- **View**: drag to orbit, pinch to zoom, two fingers to pan. Tap an object to select it.
- **Tools** (bar under the viewport): Orbit, Move (slide on the ground), Lift (up/down), Spin, Size. Drag in the viewport to apply the tool to the selected object. Snap rounds the result on release.
- **Shapes**: Cube, Sphere, Cylinder, Cone, Pyramid, Torus, Plane.
- **Xform**: step position, rotation and scale per axis; drop to floor; reset.
- **Edit**: undo/redo, duplicate, delete, prev/next, hide/show, focus.
- **Look**: 12 colours, metal and roughness, wireframe, grid.
- **Sim**: body type (static/dynamic), player, keyframes with A/B/auto triggers. Press **Play**: D-pad moves the player, Jump jumps, dynamic bodies fall and collide.
- **File**: Export GLB (to `Downloads/GLORIFY`), save/load scene, demo scene. The scene autosaves.

Exported GLB files include PBR materials, node transforms and keyframes as a glTF animation.

## Files
- `engine.py` - pure-Python 3D engine (meshes, camera, lighting, picking, physics, GLB writer)
- `mobile_main.py` - Kivy interface with raised 3D buttons
- `assets/` - app icon, adaptive icon layers, splash, logo

## Build the APK
1. Upload this folder to a GitHub repository (branch `main`).
2. Open **Actions**, run **Build GLORIFY Android APK** (or push a change).
3. Download the `GLORIFY-Android-APK` artifact. The first build takes about 20 to 40 minutes.

## Run on a computer
```
pip install kivy==2.3.0
python main.py
```
