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

    readonly property var frustumBounds: (world && world.topologyRevision >= 0)
        ? world.frustumBoundsForScreen(
            screenGeometry.x,
            screenGeometry.y,
            effectiveScreenW,
            effectiveScreenH
        )
        : ({ left: -2.0, right: 2.0, bottom: -1.125, top: 1.125, near: 4.0, far: 2200.0 })

    readonly property int currentThemeIndex: world ? world.themeIndex : 0
    readonly property string currentFogColor: world ? world.fogColor : "#08060A"

    // Procedural retro pixel-grain themed textures (automatically swap on floor change)
    MazeThemeTextureData {
        id: wallTextureData
        layer: "wall"
        themeIndex: root.currentThemeIndex
    }
    MazeThemeTextureData {
        id: floorTextureData
        layer: "floor"
        themeIndex: root.currentThemeIndex
    }
    MazeThemeTextureData {
        id: ceilingTextureData
        layer: "ceiling"
        themeIndex: root.currentThemeIndex
    }

    // Flat-shaded retro polyhedron geometries (exit trophy + corridor 180-deg flip egg)
    MazeGoalGeometry { id: goalPolyGeometry }
    MazeHaloGeometry { id: goalHaloGeometry }
    MazeFlipPolyGeometry { id: flipPolyGeometry }

    // Evil Neuro easter eggs: aged pixel wall poster + patrolling Vedal green turtle billboard
    MazePosterGeometry { id: posterGeometry }
    MazePosterTextureData { id: posterTextureData }
    MazeBillboardQuadGeometry { id: vedalQuadGeometry }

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
            clearColor: root.currentFogColor
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.Medium
            temporalAAEnabled: false
            aoEnabled: false
            tonemapMode: SceneEnvironment.TonemapModeFilmic
            fog: Fog {
                enabled: true
                color: root.currentFogColor
                depthEnabled: true
                depthNear: 155
                depthFar: 860
                depthCurve: 1.45
            }
        }

        // Native off-axis FrustumCamera: calibrated clip planes, exact fog depth & zero seam jump
        FrustumCamera {
            id: mainCamera
            position: root.world ? root.world.cameraPosition : Qt.vector3d(50, 50, 50)
            eulerRotation: Qt.vector3d(
                0.0,
                root.world ? root.world.cameraYaw : 0.0,
                root.world ? root.world.cameraRoll : 0.0
            )
            clipNear: root.frustumBounds.near
            clipFar: root.frustumBounds.far
            left: root.frustumBounds.left
            right: root.frustumBounds.right
            bottom: root.frustumBounds.bottom
            top: root.frustumBounds.top
        }

        // Dim, moody 90s OpenGL ambient & oblique fill (eliminates flat daylight washout)
        DirectionalLight {
            eulerRotation: Qt.vector3d(-34, -22, 0)
            color: "#DFD4C4"
            brightness: 0.24
            ambientColor: "#141118"
        }

        // Restrained warm corridor lantern moving with the first-person camera
        PointLight {
            position: mainCamera.position
            color: "#FFEBD2"
            brightness: 1.05
            constantFade: 1.0
            linearFade: 0.56
            quadraticFade: 0.34
        }

        // Warm golden beacon light radiating from the spinning exit polyhedron
        PointLight {
            position: root.world ? root.world.goalPosition : Qt.vector3d(50, 50, 50)
            color: "#FFD25A"
            brightness: 1.95
            constantFade: 1.0
            linearFade: 0.55
            quadraticFade: 0.42
        }

        // 1. Merged maze wall geometry (single draw call + nearest pixel art + retro shader)
        Model {
            id: mazeWallsModel
            geometry: MazeLayerGeometry {
                world: root.world
                layer: "walls"
                revision: root.world ? root.world.mazeRevision : 0
            }
            materials: CustomMaterial {
                shadingMode: CustomMaterial.Shaded
                cullMode: Material.BackFaceCulling
                fragmentShader: "shaders/maze_retro.frag"
                property TextureInput uBaseMap: TextureInput {
                    enabled: true
                    texture: Texture {
                        textureData: wallTextureData
                        magFilter: Texture.Nearest
                        minFilter: Texture.Nearest
                        mipFilter: Texture.None
                        generateMipmaps: false
                        tilingModeHorizontal: Texture.Repeat
                        tilingModeVertical: Texture.Repeat
                    }
                }
                property vector3d uCameraPos: mainCamera.position
                property vector3d uGoalPos: root.world ? root.world.goalPosition : Qt.vector3d(50, 50, 50)
                property real uLayerKind: 0.0
                property real uRoughness: root.world ? root.world.wallRoughness : 0.94
                property real uMetalness: root.world ? root.world.wallMetalness : 0.0
                property real uSpecAmount: root.world ? root.world.wallSpecular : 0.12
            }
        }

        // 2. Merged maze floor geometry (single draw call + baked wall-edge AO)
        Model {
            id: mazeFloorModel
            geometry: MazeLayerGeometry {
                world: root.world
                layer: "floor"
                revision: root.world ? root.world.mazeRevision : 0
            }
            materials: CustomMaterial {
                shadingMode: CustomMaterial.Shaded
                cullMode: Material.BackFaceCulling
                fragmentShader: "shaders/maze_retro.frag"
                property TextureInput uBaseMap: TextureInput {
                    enabled: true
                    texture: Texture {
                        textureData: floorTextureData
                        magFilter: Texture.Nearest
                        minFilter: Texture.Nearest
                        mipFilter: Texture.None
                        generateMipmaps: false
                        tilingModeHorizontal: Texture.Repeat
                        tilingModeVertical: Texture.Repeat
                    }
                }
                property vector3d uCameraPos: mainCamera.position
                property vector3d uGoalPos: root.world ? root.world.goalPosition : Qt.vector3d(50, 50, 50)
                property real uLayerKind: 1.0
                property real uRoughness: root.world ? root.world.floorRoughness : 0.84
                property real uMetalness: root.world ? root.world.floorMetalness : 0.0
                property real uSpecAmount: root.world ? root.world.floorSpecular : 0.16
            }
        }

        // 3. Merged maze ceiling geometry (single draw call + baked wall-edge AO)
        Model {
            id: mazeCeilingModel
            geometry: MazeLayerGeometry {
                world: root.world
                layer: "ceiling"
                revision: root.world ? root.world.mazeRevision : 0
            }
            materials: CustomMaterial {
                shadingMode: CustomMaterial.Shaded
                cullMode: Material.BackFaceCulling
                fragmentShader: "shaders/maze_retro.frag"
                property TextureInput uBaseMap: TextureInput {
                    enabled: true
                    texture: Texture {
                        textureData: ceilingTextureData
                        magFilter: Texture.Nearest
                        minFilter: Texture.Nearest
                        mipFilter: Texture.None
                        generateMipmaps: false
                        tilingModeHorizontal: Texture.Repeat
                        tilingModeVertical: Texture.Repeat
                    }
                }
                property vector3d uCameraPos: mainCamera.position
                property vector3d uGoalPos: root.world ? root.world.goalPosition : Qt.vector3d(50, 50, 50)
                property real uLayerKind: 2.0
                property real uRoughness: root.world ? root.world.ceilingRoughness : 0.96
                property real uMetalness: root.world ? root.world.ceilingMetalness : 0.0
                property real uSpecAmount: root.world ? root.world.ceilingSpecular : 0.08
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
                    baseColor: "#FFD859"
                    emissiveFactor: Qt.vector3d(0.62, 0.40, 0.06)
                    roughness: 0.24
                    metalness: 0.45
                }
            }

            Model {
                geometry: goalHaloGeometry
                eulerRotation: root.world ? root.world.haloRotation : Qt.vector3d(24, 0, 18)
                materials: PrincipledMaterial {
                    cullMode: Material.BackFaceCulling
                    baseColor: "#5CE6FF"
                    emissiveFactor: Qt.vector3d(0.14, 0.58, 0.72)
                    roughness: 0.22
                    metalness: 0.35
                }
            }
        }

        // 5. Classic floating corridor flip-polyhedron easter egg #0 (triggers 180-deg ceiling walk)
        Node {
            visible: root.world ? root.world.egg0Visible : false
            position: root.world ? root.world.egg0Position : Qt.vector3d(0, -500, 0)
            scale: {
                var s = root.world ? root.world.egg0Scale : 0.0
                return Qt.vector3d(s, s, s)
            }

            PointLight {
                visible: root.world ? root.world.egg0Visible : false
                color: "#9B6CFF"
                brightness: 0.85
                constantFade: 1.0
                linearFade: 0.90
                quadraticFade: 0.85
            }

            Model {
                geometry: flipPolyGeometry
                eulerRotation: root.world ? root.world.egg0Rotation : Qt.vector3d(0, 0, 0)
                materials: PrincipledMaterial {
                    cullMode: Material.BackFaceCulling
                    baseColor: "#B388FF"
                    emissiveFactor: Qt.vector3d(0.36, 0.16, 0.68)
                    roughness: 0.18
                    metalness: 0.55
                }
            }
        }

        // 6. Classic floating corridor flip-polyhedron easter egg #1 (flips back upright)
        Node {
            visible: root.world ? root.world.egg1Visible : false
            position: root.world ? root.world.egg1Position : Qt.vector3d(0, -500, 0)
            scale: {
                var s = root.world ? root.world.egg1Scale : 0.0
                return Qt.vector3d(s, s, s)
            }

            PointLight {
                visible: root.world ? root.world.egg1Visible : false
                color: "#4DFFD2"
                brightness: 0.85
                constantFade: 1.0
                linearFade: 0.90
                quadraticFade: 0.85
            }

            Model {
                geometry: flipPolyGeometry
                eulerRotation: root.world ? root.world.egg1Rotation : Qt.vector3d(0, 0, 0)
                materials: PrincipledMaterial {
                    cullMode: Material.BackFaceCulling
                    baseColor: "#5CFFE0"
                    emissiveFactor: Qt.vector3d(0.10, 0.56, 0.46)
                    roughness: 0.18
                    metalness: 0.55
                }
            }
        }

        // 7. Evil Neuro retro pixel wall posters (aged frame + dark vignette, Nearest filtered)
        Repeater3D {
            model: root.world ? root.world.posters : []

            Model {
                id: posterModel
                required property var modelData
                position: Qt.vector3d(modelData.x, modelData.y, modelData.z)
                eulerRotation: Qt.vector3d(0.0, modelData.ry, 0.0)
                geometry: posterGeometry
                materials: CustomMaterial {
                    shadingMode: CustomMaterial.Shaded
                    cullMode: Material.BackFaceCulling
                    fragmentShader: "shaders/maze_retro.frag"
                    property TextureInput uBaseMap: TextureInput {
                        enabled: true
                        texture: Texture {
                            textureData: posterTextureData
                            magFilter: Texture.Nearest
                            minFilter: Texture.Nearest
                            mipFilter: Texture.None
                            generateMipmaps: false
                        }
                    }
                    property vector3d uCameraPos: mainCamera.position
                    property vector3d uGoalPos: root.world ? root.world.goalPosition : Qt.vector3d(50, 50, 50)
                    property real uLayerKind: 0.0
                    property real uRoughness: 0.90
                    property real uMetalness: 0.0
                    property real uSpecAmount: 0.10
                }
            }
        }

        // 8. Patrolling Vedal green turtle camera-facing billboard sprite on corridor floor
        Model {
            id: vedalTurtleModel
            visible: root.world ? (root.world.vedalVisible && root.world.vedalTextureUrl.length > 0) : false
            position: root.world ? root.world.vedalPosition : Qt.vector3d(0, -500, 0)
            eulerRotation: Qt.vector3d(
                0.0,
                root.world ? root.world.cameraYaw : 0.0,
                root.world ? root.world.vedalRoll : 0.0
            )
            geometry: vedalQuadGeometry
            materials: PrincipledMaterial {
                cullMode: Material.NoCulling
                alphaMode: PrincipledMaterial.Blend
                roughness: 0.85
                metalness: 0.0
                baseColor: "#DCDCDC"
                emissiveFactor: Qt.vector3d(0.10, 0.14, 0.10)
                baseColorMap: Texture {
                    source: root.world ? root.world.vedalTextureUrl : ""
                    magFilter: Texture.Nearest
                    minFilter: Texture.Nearest
                    mipFilter: Texture.None
                    generateMipmaps: false
                }
            }
        }
    }

    // Smooth fade-to-black curtain synchronized across all screens during floor transition
    Rectangle {
        anchors.fill: parent
        color: "#000000"
        opacity: root.world ? root.world.fadeOpacity : 0.0
        visible: opacity > 0.001
    }
}
