import QtQuick
import QtQuick.Window
import QtQuick3D
import AquaLumbar3D 1.0

Item {
    id: root

    signal renderError(string errorString)

    // Logical screen rectangle & native devicePixelRatio (injected from hostWindow.targetScreen)
    property rect screenGeometry: Qt.rect(0, 0, Math.max(1, width), Math.max(1, height))
    property real screenDevicePixelRatio: 0.0
    property bool rhiChecked: false

    // Strict 1.0x native physical-pixel DPR (matches Aquarium3DView VRAM discipline)
    readonly property real effectiveDpr: Math.max(
        1.0,
        screenDevicePixelRatio > 0
            ? screenDevicePixelRatio
            : ((Window.window && Window.window.devicePixelRatio > 0)
                ? Window.window.devicePixelRatio
                : (Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1.0))
    )

    // Shared multi-screen 3D Maze world state (falls back to localWorld in standalone tests)
    MazeWorldState { id: localWorld }
    readonly property bool hasSharedWorld: typeof mazeWorld !== "undefined" && mazeWorld !== null
    readonly property var world: hasSharedWorld ? mazeWorld : localWorld

    readonly property real effectiveScreenW: Math.max(1, screenGeometry.width > 0 ? screenGeometry.width : width)
    readonly property real effectiveScreenH: Math.max(1, screenGeometry.height > 0 ? screenGeometry.height : height)

    // Procedural retro pixel-grain textures & static goal geometries
    MazeBrickTextureData { id: brickTextureData }
    MazeFloorTextureData { id: floorTextureData }
    MazeCeilingTextureData { id: ceilingTextureData }
    MazeGoalGeometry { id: goalPolyGeometry }
    MazeHaloGeometry { id: goalHaloGeometry }

    Component.onCompleted: checkRhiSupport()
    GraphicsInfo.onApiChanged: checkRhiSupport()

    function checkRhiSupport() {
        if (rhiChecked) {
            return
        }
        if (GraphicsInfo.api === GraphicsInfo.Software || GraphicsInfo.api === GraphicsInfo.Null) {
            rhiChecked = true
            renderError("Qt Quick is running on non-RHI Software renderer")
        }
    }

    function stepSimulation(dt) {
        if (world) {
            world.step(dt)
        }
    }

    // Standalone local timer (only runs when Maze3DView is instantiated without main.py mazeWorld)
    Timer {
        interval: 33
        repeat: true
        running: !root.hasSharedWorld && root.visible && !root.rhiChecked
        onTriggered: {
            root.checkRhiSupport()
            localWorld.step(0.033)
        }
    }

    // Main 3D Maze Viewport
    View3D {
        id: view3d
        anchors.fill: parent
        renderMode: View3D.Offscreen
        explicitTextureWidth: Math.max(1, Math.round(width * root.effectiveDpr))
        explicitTextureHeight: Math.max(1, Math.round(height * root.effectiveDpr))

        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Color
            clearColor: "#141218"
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.Medium
            temporalAAEnabled: false
            aoEnabled: false
            tonemapMode: SceneEnvironment.TonemapModeFilmic
            fog: Fog {
                enabled: true
                color: "#141218"
                depthEnabled: true
                depthNear: 340
                depthFar: 1320
                depthCurve: 1.25
            }
        }

        // Seamless single-screen or multi-monitor off-axis panoramic camera
        CustomCamera {
            id: mainCamera
            position: root.world ? root.world.cameraPosition : Qt.vector3d(50, 50, 50)
            eulerRotation: Qt.vector3d(0.0, root.world ? root.world.cameraYaw : 0.0, 0.0)
            projection: (root.world && root.world.topologyRevision >= 0)
                ? root.world.frustumForScreen(
                    root.screenGeometry.x,
                    root.screenGeometry.y,
                    root.effectiveScreenW,
                    root.effectiveScreenH
                )
                : Qt.matrix4x4()
        }

        // Directional fill gives subtle classic N/S vs E/W brick wall contrast
        DirectionalLight {
            eulerRotation: Qt.vector3d(-38, -28, 0)
            color: "#FFF4E4"
            brightness: 0.48
            ambientColor: "#423B34"
        }

        // First-person corridor headlamp light moving with the camera
        PointLight {
            position: mainCamera.position
            color: "#FFF6E8"
            brightness: 1.95
            constantFade: 1.0
            linearFade: 0.30
            quadraticFade: 0.10
        }

        // Warm golden beacon light radiating from the spinning exit polyhedron
        PointLight {
            position: root.world ? root.world.goalPosition : Qt.vector3d(50, 50, 50)
            color: "#FFD966"
            brightness: 2.65
            constantFade: 1.0
            linearFade: 0.45
            quadraticFade: 0.28
        }

        // 1. Merged red-brick wall geometry (single lightweight draw call)
        Model {
            id: mazeWallsModel
            geometry: MazeLayerGeometry {
                world: root.world
                layer: "walls"
                revision: root.world ? root.world.mazeRevision : 0
            }
            materials: PrincipledMaterial {
                cullMode: Material.BackFaceCulling
                roughness: 0.88
                metalness: 0.0
                baseColorMap: Texture {
                    textureData: brickTextureData
                    magFilter: Texture.Nearest
                    minFilter: Texture.Nearest
                    mipFilter: Texture.None
                    generateMipmaps: false
                    tilingModeHorizontal: Texture.Repeat
                    tilingModeVertical: Texture.Repeat
                }
            }
        }

        // 2. Merged wood-plank floor geometry (single lightweight draw call)
        Model {
            id: mazeFloorModel
            geometry: MazeLayerGeometry {
                world: root.world
                layer: "floor"
                revision: root.world ? root.world.mazeRevision : 0
            }
            materials: PrincipledMaterial {
                cullMode: Material.BackFaceCulling
                roughness: 0.78
                metalness: 0.0
                baseColorMap: Texture {
                    textureData: floorTextureData
                    magFilter: Texture.Nearest
                    minFilter: Texture.Nearest
                    mipFilter: Texture.None
                    generateMipmaps: false
                    tilingModeHorizontal: Texture.Repeat
                    tilingModeVertical: Texture.Repeat
                }
            }
        }

        // 3. Merged gray-white acoustic ceiling geometry (single lightweight draw call)
        Model {
            id: mazeCeilingModel
            geometry: MazeLayerGeometry {
                world: root.world
                layer: "ceiling"
                revision: root.world ? root.world.mazeRevision : 0
            }
            materials: PrincipledMaterial {
                cullMode: Material.BackFaceCulling
                roughness: 0.92
                metalness: 0.0
                baseColorMap: Texture {
                    textureData: ceilingTextureData
                    magFilter: Texture.Nearest
                    minFilter: Texture.Nearest
                    mipFilter: Texture.None
                    generateMipmaps: false
                    tilingModeHorizontal: Texture.Repeat
                    tilingModeVertical: Texture.Repeat
                }
            }
        }

        // 4. Spinning retro glowing polyhedron + orbiting cyan halo at the maze exit
        Node {
            position: root.world ? root.world.goalPosition : Qt.vector3d(50, 50, 50)

            Model {
                geometry: goalPolyGeometry
                eulerRotation: root.world ? root.world.goalRotation : Qt.vector3d(0, 0, 0)
                materials: PrincipledMaterial {
                    cullMode: Material.BackFaceCulling
                    baseColor: "#FFE066"
                    emissiveFactor: Qt.vector3d(0.72, 0.48, 0.08)
                    roughness: 0.22
                    metalness: 0.45
                }
            }

            Model {
                geometry: goalHaloGeometry
                eulerRotation: root.world ? root.world.haloRotation : Qt.vector3d(24, 0, 18)
                materials: PrincipledMaterial {
                    cullMode: Material.BackFaceCulling
                    baseColor: "#66F0FF"
                    emissiveFactor: Qt.vector3d(0.18, 0.72, 0.85)
                    roughness: 0.20
                    metalness: 0.35
                }
            }
        }
    }

    // Smooth fade-to-black curtain synchronized across all screens during level transition
    Rectangle {
        anchors.fill: parent
        color: "#000000"
        opacity: root.world ? root.world.fadeOpacity : 0.0
        visible: opacity > 0.001
    }
}
