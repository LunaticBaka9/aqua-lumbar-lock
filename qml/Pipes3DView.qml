import QtQuick
import QtQuick.Window
import QtQuick3D
import AquaLumbar3D 1.0

Item {
    id: root

    signal renderError(string errorString)

    property rect screenGeometry: Qt.rect(0, 0, Math.max(1, width), Math.max(1, height))
    property real screenDevicePixelRatio: 0.0
    property bool rhiChecked: false

    // Strict 1.0x native physical-pixel DPR (matches Aquarium3DView / Maze3DView VRAM budget)
    readonly property real effectiveDpr: Math.max(
        1.0,
        screenDevicePixelRatio > 0
            ? screenDevicePixelRatio
            : ((Window.window && Window.window.devicePixelRatio > 0)
                ? Window.window.devicePixelRatio
                : (Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1.0))
    )

    // Shared multi-screen 3D Pipes world state (falls back to localWorld in standalone tests)
    PipesWorldState { id: localWorld }
    readonly property bool hasSharedWorld: typeof pipesWorld !== "undefined" && pipesWorld !== null
    readonly property var world: hasSharedWorld ? pipesWorld : localWorld

    readonly property real effectiveScreenW: Math.max(1, screenGeometry.width > 0 ? screenGeometry.width : width)
    readonly property real effectiveScreenH: Math.max(1, screenGeometry.height > 0 ? screenGeometry.height : height)

    readonly property var frustumBounds: (world && world.topologyRevision >= 0)
        ? world.frustumBoundsForScreen(
            screenGeometry.x,
            screenGeometry.y,
            effectiveScreenW,
            effectiveScreenH
        )
        : ({ left: -4.0, right: 4.0, bottom: -2.25, top: 2.25, near: 10.0, far: 2600.0 })

    // Shared static low-poly geometries for active head, Utah Teapot, Harpoon, and Evil sprite plaque
    PipesHeadCylinderGeometry { id: headCylinderGeometry }
    PipesTeapotGeometry { id: teapotGeometry }
    PipesHarpoonGeometry { id: harpoonGeometry }
    PipesSpriteQuadGeometry { id: spriteQuadGeometry }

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

    Timer {
        interval: 33
        repeat: true
        running: !root.hasSharedWorld && root.visible && !root.rhiChecked
        onTriggered: {
            root.checkRhiSupport()
            localWorld.step(0.033)
        }
    }

    View3D {
        id: view3d
        anchors.fill: parent
        renderMode: View3D.Offscreen
        explicitTextureWidth: Math.max(1, Math.round(width * root.effectiveDpr))
        explicitTextureHeight: Math.max(1, Math.round(height * root.effectiveDpr))

        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Color
            clearColor: "#000000"
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.Medium
            temporalAAEnabled: false
            aoEnabled: false
            tonemapMode: SceneEnvironment.TonemapModeFilmic
        }

        // Seamless single-screen or dual-screen off-axis orbiting FrustumCamera
        FrustumCamera {
            id: mainCamera
            position: root.world ? root.world.cameraPosition : Qt.vector3d(0, 60, 480)
            eulerRotation: root.world ? root.world.cameraRotation : Qt.vector3d(-6, 0, 0)
            clipNear: root.frustumBounds.near
            clipFar: root.frustumBounds.far
            left: root.frustumBounds.left
            right: root.frustumBounds.right
            bottom: root.frustumBounds.bottom
            top: root.frustumBounds.top
        }

        // Multi-directional glossy studio lighting (Win95 OpenGL specular plastic/metal vibe)
        DirectionalLight {
            eulerRotation: Qt.vector3d(-38, -32, 0)
            color: "#FFFFFF"
            brightness: 1.45
            ambientColor: "#14161D"
        }

        DirectionalLight {
            eulerRotation: Qt.vector3d(24, 142, 0)
            color: "#8EB8FF"
            brightness: 0.72
        }

        DirectionalLight {
            eulerRotation: Qt.vector3d(52, -125, 0)
            color: "#FFD2B8"
            brightness: 0.48
        }

        // 1. All finalized pipe segments & sphere elbow joints in ONE single merged draw call
        Model {
            id: mergedPipesModel
            geometry: PipesMergedGeometry {
                world: root.world
                revision: root.world ? root.world.meshRevision : 0
            }
            materials: PrincipledMaterial {
                vertexColorsEnabled: true
                baseColor: "#FFFFFF"
                cullMode: Material.BackFaceCulling
                roughness: 0.18
                metalness: 0.36
                specularAmount: 0.96
                clearcoatAmount: 0.52
                clearcoatRoughnessAmount: 0.12
            }
        }

        // 2. Actively growing pipe head cylinder (smooth 30fps extension without full re-upload)
        Model {
            id: activePipeHead
            visible: root.world ? root.world.headVisible : false
            position: root.world ? root.world.headPosition : Qt.vector3d(0, 0, 0)
            eulerRotation: root.world ? root.world.headRotation : Qt.vector3d(0, 0, 0)
            scale: Qt.vector3d(1.0, root.world ? root.world.headLength : 0.1, 1.0)
            geometry: headCylinderGeometry
            materials: PrincipledMaterial {
                vertexColorsEnabled: false
                baseColor: root.world ? root.world.headColor : "#1FBDEA"
                cullMode: Material.BackFaceCulling
                roughness: 0.18
                metalness: 0.36
                specularAmount: 0.96
                clearcoatAmount: 0.52
                clearcoatRoughnessAmount: 0.12
            }
        }

        // 3. Rare classic Utah Teapot corner joints (~2.5% probability or F10)
        Repeater3D {
            model: root.world ? root.world.teapots : []

            Model {
                id: teapotModel
                required property var modelData
                position: Qt.vector3d(modelData.x, modelData.y, modelData.z)
                eulerRotation: Qt.vector3d(0.0, modelData.ry + (root.world ? root.world.elapsed * 22.0 : 0.0), 0.0)
                geometry: teapotGeometry
                materials: PrincipledMaterial {
                    vertexColorsEnabled: false
                    baseColor: teapotModel.modelData.color
                    cullMode: Material.NoCulling
                    roughness: 0.16
                    metalness: 0.42
                    specularAmount: 0.98
                    clearcoatAmount: 0.60
                    clearcoatRoughnessAmount: 0.10
                }
            }
        }

        // 4. Rare Evil Neuro black-red Harpoon corner props (~2% or F9)
        Repeater3D {
            model: root.world ? root.world.harpoons : []

            Model {
                id: harpoonModel
                required property var modelData
                position: Qt.vector3d(modelData.x, modelData.y, modelData.z)
                eulerRotation: Qt.vector3d(
                    modelData.rx,
                    modelData.ry + (root.world ? root.world.elapsed * 32.0 : 0.0),
                    modelData.rz
                )
                geometry: harpoonGeometry
                materials: PrincipledMaterial {
                    vertexColorsEnabled: true
                    baseColor: "#FFFFFF"
                    cullMode: Material.BackFaceCulling
                    roughness: 0.22
                    metalness: 0.58
                    specularAmount: 0.95
                    emissiveFactor: Qt.vector3d(0.10, 0.01, 0.02)
                }
            }
        }

        // 5. Rare Evil Neuro floating evil_sprite.png billboard plaques (~2% or F9)
        Repeater3D {
            model: root.world ? root.world.sprites : []

            Model {
                id: spriteModel
                required property var modelData
                position: Qt.vector3d(
                    modelData.x,
                    modelData.y + Math.sin((root.world ? root.world.elapsed : 0.0) * 2.8) * 3.0,
                    modelData.z
                )
                eulerRotation: Qt.vector3d(0.0, root.world ? root.world.cameraYaw : 0.0, 0.0)
                geometry: spriteQuadGeometry
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    cullMode: Material.NoCulling
                    alphaMode: PrincipledMaterial.Blend
                    baseColor: "#FFFFFF"
                    baseColorMap: Texture {
                        source: root.world ? root.world.evilSpriteUrl : ""
                        magFilter: Texture.Nearest
                        minFilter: Texture.Nearest
                        mipFilter: Texture.None
                        generateMipmaps: false
                    }
                }
            }
        }
    }

    // Smooth black fade curtain synchronized across all screens during reset cycle
    Rectangle {
        anchors.fill: parent
        color: "#000000"
        opacity: root.world ? root.world.fadeOpacity : 0.0
        visible: opacity > 0.001
    }
}
