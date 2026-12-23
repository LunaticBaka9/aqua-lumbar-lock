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
        : ({ left: -5.0, right: 5.0, bottom: -2.8, top: 2.8, near: 12.0, far: 3200.0 })

    readonly property real glitchStrength: world ? world.glitchIntensity : 0.0

    // Shared static geometries for active growing tip, Utah Teapot, 2-part Harpoon & Evil sprite
    PipesHeadCylinderGeometry { id: headCylinderGeometry }
    PipesTeapotGeometry { id: teapotGeometry }
    PipesHarpoonShaftGeometry { id: harpoonShaftGeometry }
    PipesHarpoonBladeGeometry { id: harpoonBladeGeometry }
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

    // Pure black backdrop behind View3D so micro-jitter never exposes gaps
    Rectangle {
        anchors.fill: parent
        color: "#000000"
    }

    View3D {
        id: view3d
        x: root.glitchStrength > 0.01 ? Math.sin((root.world ? root.world.elapsed : 0.0) * 190.0) * 3.5 * root.glitchStrength : 0.0
        y: 0
        width: parent.width
        height: parent.height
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
            // Crisp vibrant 90s OpenGL Blinn-Phong colors & sharp white specular highlights
            tonemapMode: SceneEnvironment.TonemapModeLinear
        }

        // Seamless single-screen or dual-screen off-axis orbiting FrustumCamera
        FrustumCamera {
            id: mainCamera
            position: root.world ? root.world.cameraPosition : Qt.vector3d(0, 42, 610)
            eulerRotation: root.world ? root.world.cameraRotation : Qt.vector3d(-4.0, 0, 0)
            clipNear: root.frustumBounds.near
            clipFar: root.frustumBounds.far
            left: root.frustumBounds.left
            right: root.frustumBounds.right
            bottom: root.frustumBounds.bottom
            top: root.frustumBounds.top
        }

        // 1. Bright overhead-front-left key directional light + clean subtle ambient
        DirectionalLight {
            eulerRotation: Qt.vector3d(-34, -28, 0)
            color: "#FFFFFF"
            brightness: 2.15
            ambientColor: "#2C303D"
        }

        // 2. Camera-following frontal fill light: creates crisp glossy white highlight bar on every pipe
        DirectionalLight {
            eulerRotation: mainCamera.eulerRotation
            color: "#FFFFFF"
            brightness: 1.50
        }

        // 3. Cool right-side specular rim light for rich cylindrical curvature
        DirectionalLight {
            eulerRotation: Qt.vector3d(18, 138, 0)
            color: "#A4CCFF"
            brightness: 0.95
        }

        // 4. Warm underside bounce light so lower arcs stay vivid rather than muddy
        DirectionalLight {
            eulerRotation: Qt.vector3d(52, -135, 0)
            color: "#FFE0C2"
            brightness: 0.68
        }

        // 11 Dedicated Material Buckets (9 classic vibrant colors + Evil obsidian shaft + Evil emissive crimson joints)
        Repeater3D {
            model: root.world ? root.world.buckets : []

            Model {
                id: bucketModel
                required property var modelData
                geometry: PipesBucketGeometry {
                    world: root.world
                    bucketIndex: bucketModel.modelData.bucketIndex
                    revision: (root.world && root.world.bucketRevisions.length > bucketModel.modelData.bucketIndex)
                        ? root.world.bucketRevisions[bucketModel.modelData.bucketIndex]
                        : 0
                }
                materials: PrincipledMaterial {
                    vertexColorsEnabled: false
                    baseColor: bucketModel.modelData.color
                    cullMode: Material.BackFaceCulling
                    roughness: bucketModel.modelData.roughness
                    metalness: bucketModel.modelData.metalness
                    specularAmount: bucketModel.modelData.specular
                    emissiveFactor: Qt.vector3d(
                        bucketModel.modelData.emR,
                        bucketModel.modelData.emG,
                        bucketModel.modelData.emB
                    )
                }
            }
        }

        // 3 concurrent actively growing pipe tips (smooth 30fps extension without full re-upload)
        Model {
            id: activePipeHead0
            visible: root.world ? root.world.head0Visible : false
            position: root.world ? root.world.head0Position : Qt.vector3d(0, 0, 0)
            eulerRotation: root.world ? root.world.head0Rotation : Qt.vector3d(0, 0, 0)
            scale: Qt.vector3d(1.0, root.world ? root.world.head0Length : 0.1, 1.0)
            geometry: headCylinderGeometry
            materials: PrincipledMaterial {
                vertexColorsEnabled: false
                baseColor: root.world ? root.world.head0Color : "#12E0F0"
                cullMode: Material.BackFaceCulling
                roughness: root.world ? root.world.head0Roughness : 0.17
                metalness: root.world ? root.world.head0Metalness : 0.08
                specularAmount: 1.0
            }
        }

        Model {
            id: activePipeHead1
            visible: root.world ? root.world.head1Visible : false
            position: root.world ? root.world.head1Position : Qt.vector3d(0, 0, 0)
            eulerRotation: root.world ? root.world.head1Rotation : Qt.vector3d(0, 0, 0)
            scale: Qt.vector3d(1.0, root.world ? root.world.head1Length : 0.1, 1.0)
            geometry: headCylinderGeometry
            materials: PrincipledMaterial {
                vertexColorsEnabled: false
                baseColor: root.world ? root.world.head1Color : "#F22634"
                cullMode: Material.BackFaceCulling
                roughness: root.world ? root.world.head1Roughness : 0.17
                metalness: root.world ? root.world.head1Metalness : 0.08
                specularAmount: 1.0
            }
        }

        Model {
            id: activePipeHead2
            visible: root.world ? root.world.head2Visible : false
            position: root.world ? root.world.head2Position : Qt.vector3d(0, 0, 0)
            eulerRotation: root.world ? root.world.head2Rotation : Qt.vector3d(0, 0, 0)
            scale: Qt.vector3d(1.0, root.world ? root.world.head2Length : 0.1, 1.0)
            geometry: headCylinderGeometry
            materials: PrincipledMaterial {
                vertexColorsEnabled: false
                baseColor: root.world ? root.world.head2Color : "#18D856"
                cullMode: Material.BackFaceCulling
                roughness: root.world ? root.world.head2Roughness : 0.17
                metalness: root.world ? root.world.head2Metalness : 0.08
                specularAmount: 1.0
            }
        }

        // Classic Utah Teapot corner joints (~2.5% probability or F10) inheriting pipe high-gloss color
        Repeater3D {
            model: root.world ? root.world.teapots : []

            Model {
                id: teapotModel
                required property var modelData
                position: Qt.vector3d(modelData.x, modelData.y, modelData.z)
                eulerRotation: Qt.vector3d(0.0, modelData.ry + (root.world ? root.world.elapsed * 24.0 : 0.0), 0.0)
                geometry: teapotGeometry
                materials: PrincipledMaterial {
                    vertexColorsEnabled: false
                    baseColor: teapotModel.modelData.color
                    cullMode: Material.BackFaceCulling
                    roughness: 0.16
                    metalness: 0.18
                    specularAmount: 1.0
                }
            }
        }

        // Evil Neuro 2-part Black-Red Harpoon piercing corner elbows (glossy obsidian shaft + glowing crimson blade)
        Repeater3D {
            model: root.world ? root.world.harpoons : []

            Node {
                id: harpoonNode
                required property var modelData
                position: Qt.vector3d(modelData.x, modelData.y, modelData.z)
                eulerRotation: Qt.vector3d(
                    modelData.rx,
                    modelData.ry + (root.world ? root.world.elapsed * 32.0 : 0.0),
                    modelData.rz
                )

                Model {
                    geometry: harpoonShaftGeometry
                    materials: PrincipledMaterial {
                        vertexColorsEnabled: false
                        baseColor: "#322E3D"
                        cullMode: Material.BackFaceCulling
                        roughness: 0.18
                        metalness: 0.24
                        specularAmount: 1.0
                        emissiveFactor: Qt.vector3d(0.04, 0.03, 0.05)
                    }
                }

                Model {
                    geometry: harpoonBladeGeometry
                    materials: PrincipledMaterial {
                        vertexColorsEnabled: false
                        baseColor: "#FF1A38"
                        cullMode: Material.BackFaceCulling
                        roughness: 0.15
                        metalness: 0.16
                        specularAmount: 1.0
                        emissiveFactor: Qt.vector3d(0.88, 0.06, 0.12)
                    }
                }
            }
        }

        // Evil Neuro unlit Nearest-filtered evil_sprite.png billboard floating clearly above elbow
        Repeater3D {
            model: root.world ? root.world.sprites : []

            Model {
                id: spriteModel
                required property var modelData
                position: Qt.vector3d(
                    modelData.x,
                    modelData.y + Math.sin((root.world ? root.world.elapsed : 0.0) * 3.0 + modelData.phase) * 3.8,
                    modelData.z
                )
                eulerRotation: Qt.vector3d(
                    root.world ? root.world.cameraPitch : 0.0,
                    root.world ? root.world.cameraYaw : 0.0,
                    0.0
                )
                geometry: spriteQuadGeometry
                materials: PrincipledMaterial {
                    lighting: PrincipledMaterial.NoLighting
                    vertexColorsEnabled: false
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

    // Brief 120ms subtle crimson scanline glitch accent when an Evil Neuro easter egg triggers
    Item {
        anchors.fill: parent
        visible: root.glitchStrength > 0.01
        opacity: root.glitchStrength * 0.45

        Rectangle {
            x: 0
            y: parent.height * 0.28
            width: parent.width
            height: 2
            color: "#E81530"
        }
        Rectangle {
            x: 0
            y: parent.height * 0.71
            width: parent.width
            height: 3
            color: "#9E0D22"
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
