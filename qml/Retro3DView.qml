import QtQuick
import QtQuick.Window
import QtQuick3D
import AquaLumbar3D 1.0

Item {
    id: root

    signal renderError(string errorString)

    // Primary screen renders slot 0; secondary screen renders slot 1 (paired sister logo)
    property bool isPrimaryScreen: true
    property rect screenGeometry: Qt.rect(0, 0, Math.max(1, width), Math.max(1, height))
    property real screenDevicePixelRatio: 0.0
    property bool rhiChecked: false

    readonly property real effectiveDpr: Math.max(
        1.0,
        screenDevicePixelRatio > 0
            ? screenDevicePixelRatio
            : ((Window.window && Window.window.devicePixelRatio > 0)
                ? Window.window.devicePixelRatio
                : (Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1.0))
    )

    // Shared Retro 3D world state (shared cached 3D meshes, independent per-screen slot motion)
    Retro3DWorldState { id: localWorld }
    readonly property bool hasSharedWorld: typeof retro3dWorld !== "undefined" && retro3dWorld !== null
    readonly property var world: hasSharedWorld ? retro3dWorld : localWorld

    readonly property bool vgaMode: world ? world.vgaMode : false
    readonly property real viewAspect: Math.max(0.5, width / Math.max(1.0, height))

    // Native sharp physical-pixel resolution, or classic VGA 640x480-equivalent Nearest hard-upscale (F8)
    readonly property int targetTexHeight: vgaMode
        ? 480
        : Math.max(1, Math.round(height * effectiveDpr))
    readonly property int targetTexWidth: vgaMode
        ? Math.max(1, Math.round(480 * viewAspect))
        : Math.max(1, Math.round(width * effectiveDpr))

    // Per-screen sister slot bindings (Primary = slot 0, Secondary = slot 1)
    readonly property int slotLogoIndex: world
        ? (isPrimaryScreen ? world.logo0Index : world.logo1Index)
        : 0
    readonly property string slotLogoUrl: world
        ? (isPrimaryScreen ? world.logo0TextureUrl : world.logo1TextureUrl)
        : ""
    readonly property string slotChromeColor: world
        ? (isPrimaryScreen ? world.logo0ChromeColor : world.logo1ChromeColor)
        : "#ECE4F2"
    readonly property vector3d slotChromeEmissive: world
        ? (isPrimaryScreen ? world.logo0ChromeEmissive : world.logo1ChromeEmissive)
        : Qt.vector3d(0.14, 0.12, 0.15)
    readonly property string slotRimWarm: world
        ? (isPrimaryScreen ? world.logo0RimWarmColor : world.logo1RimWarmColor)
        : "#FF7A94"
    readonly property string slotRimCool: world
        ? (isPrimaryScreen ? world.logo0RimCoolColor : world.logo1RimCoolColor)
        : "#A8C8FF"
    readonly property vector3d slotCameraPos: world
        ? (isPrimaryScreen ? world.camera0Position : world.camera1Position)
        : Qt.vector3d(0, 0, 312)
    readonly property vector3d slotLogoPos: Qt.vector3d(0, 0, 0)
    readonly property vector3d slotLogoRot: world
        ? (isPrimaryScreen ? world.logo0Rotation : world.logo1Rotation)
        : Qt.vector3d(0, 0, 0)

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

    // Main Retro 3D Viewport: pure black background, NoAA, optional VGA 640x480 Nearest hard-upscale
    View3D {
        id: view3d
        anchors.fill: parent
        smooth: !root.vgaMode
        renderMode: View3D.Offscreen
        explicitTextureWidth: root.targetTexWidth
        explicitTextureHeight: root.targetTexHeight

        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Color
            clearColor: "#000000"
            antialiasingMode: SceneEnvironment.NoAA
            temporalAAEnabled: false
            aoEnabled: false
            // Crisp vibrant 90s OpenGL colors & sharp white chrome reflections
            tonemapMode: SceneEnvironment.TonemapModeLinear
        }

        // Independent centered PerspectiveCamera per monitor (48° FOV, logo spans ~58-60% width)
        PerspectiveCamera {
            id: mainCamera
            position: root.slotCameraPos
            fieldOfView: root.world ? root.world.cameraFov : 48
            clipNear: 10
            clipFar: 2600
        }

        // 1. Clean frontal key light + subtle ambient (illuminates front cap at 0° & back cap at 180°)
        DirectionalLight {
            eulerRotation: Qt.vector3d(-16, -12, 0)
            color: "#FFFFFF"
            brightness: 1.65
            ambientColor: "#2C2E38"
        }

        // 2. Steep upper-right specular kicker: razor-sharp white glints across 45-deg chrome bevels
        DirectionalLight {
            eulerRotation: Qt.vector3d(-44, 34, 0)
            color: "#FFF8F2"
            brightness: 2.05
        }

        // 3. Steep upper-left specular kicker: symmetric glint sweep when sidewalls & bevels rotate past 90°/270°
        DirectionalLight {
            eulerRotation: Qt.vector3d(-32, -48, 0)
            color: "#F2F7FF"
            brightness: 1.35
        }

        // 4. Cool left-side metallic rim light: highlights left extruded chrome sidewalls
        DirectionalLight {
            eulerRotation: Qt.vector3d(10, -108, 0)
            color: root.slotRimCool
            brightness: 1.45
        }

        // 5. Warm theme-tinted right-side rim light: gives rose/pink 90s chrome edge sheen
        DirectionalLight {
            eulerRotation: Qt.vector3d(-12, 112, 0)
            color: root.slotRimWarm
            brightness: 1.50
        }

        // Shared logo texture instance for front & back caps
        Texture {
            id: logoFaceTexture
            source: root.slotLogoUrl
            magFilter: root.vgaMode ? Texture.Nearest : Texture.Linear
            minFilter: root.vgaMode ? Texture.Nearest : Texture.Linear
            mipFilter: Texture.None
            generateMipmaps: false
            tilingModeHorizontal: Texture.ClampToEdge
            tilingModeVertical: Texture.ClampToEdge
        }

        // True Watertight 3D Extruded Solid Logo Assembly (Front/Back Caps + Chrome Bevels/Sidewalls)
        Node {
            id: logoAssembly
            position: root.slotLogoPos
            eulerRotation: root.slotLogoRot

            // Sub-mesh A: Front & Back Logo Caps (glossy acrylic sheen + self-lit floor so never murky)
            Model {
                id: capsModel
                geometry: Retro3DLayerGeometry {
                    world: root.world
                    part: "caps"
                    logoIndex: root.slotLogoIndex
                    revision: root.world ? root.world.meshRevision : 0
                }
                materials: PrincipledMaterial {
                    cullMode: Material.BackFaceCulling
                    baseColor: "#FFFFFF"
                    baseColorMap: logoFaceTexture
                    emissiveMap: logoFaceTexture
                    emissiveFactor: Qt.vector3d(0.42, 0.42, 0.42)
                    roughness: 0.25
                    metalness: 0.04
                    specularAmount: 0.88
                    clearcoatAmount: 0.45
                    clearcoatRoughnessAmount: 0.16
                }
            }

            // Sub-mesh B: Thick Extruded Sidewalls + 45-deg Chamfered Chrome Metal Bevels
            Model {
                id: chromeModel
                geometry: Retro3DLayerGeometry {
                    world: root.world
                    part: "chrome"
                    logoIndex: root.slotLogoIndex
                    revision: root.world ? root.world.meshRevision : 0
                }
                materials: PrincipledMaterial {
                    cullMode: Material.BackFaceCulling
                    baseColor: root.slotChromeColor
                    emissiveFactor: root.slotChromeEmissive
                    roughness: 0.14
                    metalness: 0.36
                    specularAmount: 1.0
                    clearcoatAmount: 0.90
                    clearcoatRoughnessAmount: 0.08
                }
            }
        }
    }
}
