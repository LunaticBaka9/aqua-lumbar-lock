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

    // Strict 1.0x native physical-pixel DPR (no >1.0x SSAA supersampling to bound VRAM)
    readonly property real effectiveDpr: Math.max(
        1.0,
        screenDevicePixelRatio > 0
            ? screenDevicePixelRatio
            : ((Window.window && Window.window.devicePixelRatio > 0)
                ? Window.window.devicePixelRatio
                : (Screen.devicePixelRatio > 0 ? Screen.devicePixelRatio : 1.0))
    )

    // Shared multi-screen 3D world state (falls back to localWorld in standalone tests)
    AquariumWorldState { id: localWorld }
    readonly property bool hasSharedWorld: typeof aquariumWorld !== "undefined" && aquariumWorld !== null
    readonly property var world: hasSharedWorld ? aquariumWorld : localWorld
    readonly property real elapsed: world ? world.elapsed : 0.0

    // Extracted Marine Aquarium 3 asset catalog & 300-bubble fine aerator plume dataset
    MA3AssetCatalog { id: ma3Catalog }
    BubblePlumeCatalog { id: bubblePlumeCatalog }
    readonly property bool useExtracted: ma3Catalog ? ma3Catalog.hasExtractedAssets : false
    readonly property bool isMultiMonitor: world ? world.isMultiMonitor : false

    readonly property real effectiveScreenW: Math.max(1, screenGeometry.width > 0 ? screenGeometry.width : width)
    readonly property real effectiveScreenH: Math.max(1, screenGeometry.height > 0 ? screenGeometry.height : height)

    readonly property var sunbeamSpan: (world && world.topologyRevision >= 0)
        ? world.horizontalSpanForScreen(
            screenGeometry.x,
            screenGeometry.y,
            effectiveScreenW,
            effectiveScreenH
        )
        : ({ offset: 0.0, scale: 1.0, fullAspect: effectiveScreenW / effectiveScreenH })

    // Shared geometries & procedural glossy bubble textures
    BubbleQuadGeometry { id: sharedBubbleQuadGeometry }
    BubbleMistQuadGeometry { id: sharedBubbleMistGeometry }
    BubbleTextureData { id: sharedBubbleTextureData }
    BubbleMistTextureData { id: sharedBubbleMistTextureData }
    FishGeometry { id: fallbackFishGeometry }
    SeabedGeometry { id: fallbackSeabedGeometry }
    CoralReefGeometry { id: fallbackCoralGeometry }

    Component {
        id: bubbleEntryComponent
        InstanceListEntry {}
    }

    // Fallback procedural fish presets (only used when assets/extracted/ is absent)
    readonly property var fallbackFishSpecs: [
        { sp: 3, sc: 1.55, x: -120, y: 24,  z: 18,   ts: 7.5, ta: 4.8, ph: 0.2 },
        { sp: 1, sc: 1.40, x: 140,  y: 42,  z: 5,    ts: 8.4, ta: 4.5, ph: 1.1 },
        { sp: 0, sc: 1.15, x: -45,  y: -8,  z: 48,   ts: 9.0, ta: 5.0, ph: 2.3 },
        { sp: 0, sc: 0.96, x: -82,  y: -22, z: 32,   ts: 9.4, ta: 4.8, ph: 3.1 },
        { sp: 2, sc: 1.32, x: 175,  y: 8,   z: -24,  ts: 8.0, ta: 4.6, ph: 4.0 },
        { sp: 4, sc: 1.18, x: -165, y: -32, z: -10,  ts: 8.8, ta: 4.9, ph: 4.9 },
        { sp: 1, sc: 1.08, x: 55,   y: 66,  z: -85,  ts: 7.8, ta: 4.4, ph: 5.4 },
        { sp: 2, sc: 1.02, x: -195, y: 58,  z: -115, ts: 7.6, ta: 4.3, ph: 0.8 },
        { sp: 3, sc: 1.12, x: 95,   y: 12,  z: -145, ts: 7.2, ta: 4.5, ph: 1.9 },
        { sp: 4, sc: 1.04, x: 180,  y: -28, z: -90,  ts: 8.6, ta: 4.7, ph: 2.7 },
        { sp: 5, sc: 0.68, x: -20,  y: 52,  z: -42,  ts: 11.5, ta: 4.2, ph: 0.4 },
        { sp: 5, sc: 0.64, x: -42,  y: 44,  z: -56,  ts: 11.8, ta: 4.1, ph: 1.4 }
    ]

    Component.onCompleted: {
        initBubbleInstances()
        applyWorldFrame()
        checkRhiSupport()
    }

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

    function initBubbleInstances() {
        var plumeItems = bubblePlumeCatalog ? bubblePlumeCatalog.instances : []
        var entries = []
        for (var b = 0; b < plumeItems.length; ++b) {
            var item = plumeItems[b]
            var entry = bubbleEntryComponent.createObject(bubblePlumeInstancing, {
                position: Qt.vector3d(0, item.phase * (useExtracted ? 128.0 : 280.0), 0),
                scale: Qt.vector3d(item.radius, item.radius, item.radius),
                eulerRotation: Qt.vector3d(0, 0, 0),
                color: Qt.rgba(item.r, item.g, item.b, item.alpha)
            })
            if (entry) {
                entries.push(entry)
            }
        }
        bubblePlumeInstancing.instances = entries
    }

    function applyWorldFrame() {
        if (!world) {
            return
        }

        // 1. Synchronize all fish nodes from the single authoritative shared 3D world state
        var ft = world.fishTransforms
        var activeRepeater = useExtracted ? ma3FishRepeater : fallbackFishRepeater
        var fishCount = Math.min(Math.floor(ft.length / 6), activeRepeater.count)
        for (var i = 0; i < fishCount; ++i) {
            var fishNode = activeRepeater.objectAt(i)
            if (fishNode) {
                var base = i * 6
                fishNode.position = Qt.vector3d(ft[base], ft[base + 1], ft[base + 2])
                fishNode.eulerRotation = Qt.vector3d(ft[base + 3], ft[base + 4], ft[base + 5])
            }
        }

        // 2. Synchronize the single global 300-bubble fine aerator plume from shared world state
        var bt = world.bubbleTransforms
        var bInst = bubblePlumeInstancing.instances
        var camYaw = world.cameraYaw
        var bubCount = Math.min(Math.floor(bt.length / 4), bInst.length)
        for (var b = 0; b < bubCount; ++b) {
            var bBase = b * 4
            var entry = bInst[b]
            var sc = bt[bBase + 3]
            entry.position = Qt.vector3d(bt[bBase], bt[bBase + 1], bt[bBase + 2])
            entry.scale = Qt.vector3d(sc, sc, sc)
            entry.eulerRotation = Qt.vector3d(0, camYaw, 0)
        }
    }

    function stepSimulation(dt) {
        if (world) {
            world.step(dt)
            applyWorldFrame()
        }
    }

    Connections {
        target: root.world
        function onFrameUpdated() {
            root.applyWorldFrame()
        }
        function onTopologyChanged() {
            root.applyWorldFrame()
        }
    }

    // Standalone local timer (only runs when Aquarium3DView is instantiated without main.py aquariumWorld)
    Timer {
        interval: 33
        repeat: true
        running: !root.hasSharedWorld && root.visible && !root.rhiChecked
        onTriggered: {
            root.checkRhiSupport()
            localWorld.step(0.033)
        }
    }

    // Authentic Marine Aquarium 3 luminous cobalt-azure to deep sea-teal water backdrop
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.00; color: "#3472CE" }
            GradientStop { position: 0.18; color: "#2B66AB" }
            GradientStop { position: 0.36; color: "#21567D" }
            GradientStop { position: 0.56; color: "#164454" }
            GradientStop { position: 0.80; color: "#0D2F3A" }
            GradientStop { position: 1.00; color: "#081C24" }
        }
    }

    // Main 3D Aquarium Viewport — exact 1:1 native physical-pixel FBO (no 1x upscale blur, no SSAA bloat)
    View3D {
        id: view3d
        anchors.fill: parent
        renderMode: View3D.Offscreen
        explicitTextureWidth: Math.max(1, Math.round(width * root.effectiveDpr))
        explicitTextureHeight: Math.max(1, Math.round(height * root.effectiveDpr))

        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            // Lightweight 2x MSAA (Medium) for crisp fin/coral edges without temporal smear or extra history FBO
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.Medium
            temporalAAEnabled: false
            aoEnabled: false
            tonemapMode: SceneEnvironment.TonemapModeFilmic
            fog: Fog {
                enabled: true
                color: "#133D50"
                depthEnabled: true
                depthNear: root.useExtracted ? (root.isMultiMonitor ? 360 : 335) : 220
                depthFar: root.useExtracted ? (root.isMultiMonitor ? 770 : 740) : 1080
                depthCurve: 1.35
            }
        }

        // Off-axis asymmetric projection camera: exact single-screen PerspectiveCamera on 1 screen,
        // seamless panoramic frustum slice across all physical displays on multi-monitor desktops.
        CustomCamera {
            id: mainCamera
            position: root.world ? root.world.cameraPosition : Qt.vector3d(0, 20, 248)
            eulerRotation: Qt.vector3d(
                root.useExtracted ? 0.0 : -4.0,
                root.world ? root.world.cameraYaw : 0.0,
                0.0
            )
            projection: (root.world && root.world.topologyRevision >= 0)
                ? root.world.frustumForScreen(
                    root.screenGeometry.x,
                    root.screenGeometry.y,
                    root.effectiveScreenW,
                    root.effectiveScreenH,
                    root.useExtracted
                )
                : Qt.matrix4x4()
        }

        // Crisp overhead aquarium key sunlight angled slightly from above-front-left
        // to sculpt upper elkhorn coral, fish backs, and rich under-ledge shadows
        DirectionalLight {
            eulerRotation: Qt.vector3d(-52, -22, 0)
            color: "#F2FAFF"
            brightness: root.useExtracted ? 1.38 : 1.35
            ambientColor: root.useExtracted ? "#0D2438" : "#0F2940"
        }

        // Gentle cool front-side aquatic fill so fish flanks & coral faces stay clear
        DirectionalLight {
            eulerRotation: Qt.vector3d(-12, 26, 0)
            color: "#7CC6EC"
            brightness: root.useExtracted ? 0.24 : 0.24
        }

        // Shared animated lightplay caustics texture (extracted from LIGHTPLAY.DDS)
        Texture {
            id: ma3CausticsTexture
            source: ma3Catalog ? ma3Catalog.causticsTextureUrl : ""
            tilingModeHorizontal: Texture.Repeat
            tilingModeVertical: Texture.Repeat
            generateMipmaps: true
            minFilter: Texture.Linear
            magFilter: Texture.Linear
            mipFilter: Texture.Linear
        }

        // ==================== EXTRACTED MA3 REEF & FISH SCENE ====================
        Node {
            visible: root.useExtracted

            // Core 34-mesh coral reef tank (gravel floor, cave, elkhorn, corals, anemones, sea fans, clam)
            Repeater3D {
                id: ma3TankRepeater
                model: root.useExtracted && ma3Catalog ? ma3Catalog.tankMeshes : []

                Model {
                    id: reefPart
                    required property var modelData
                    geometry: MA3MeshGeometry {
                        meshSource: reefPart.modelData.meshPath
                    }
                    materials: CustomMaterial {
                        shadingMode: CustomMaterial.Shaded
                        cullMode: Material.NoCulling
                        fragmentShader: "shaders/reef_textured.frag"
                        property TextureInput uBaseMap: TextureInput {
                            enabled: true
                            texture: Texture {
                                source: reefPart.modelData.textureUrl
                                generateMipmaps: true
                                minFilter: Texture.Linear
                                magFilter: Texture.Linear
                                mipFilter: Texture.Linear
                            }
                        }
                        property TextureInput uCausticsMap: TextureInput {
                            enabled: true
                            texture: ma3CausticsTexture
                        }
                        property real uTime: root.elapsed
                        property real uAlphaCutoff: 0.30
                        property real uAlbedoGain: reefPart.modelData.albedoGain
                        property real uCausticStrength: 0.34 * reefPart.modelData.causticScale
                    }
                }
            }

            // Lateral coral-sand & asymmetric reef wings (loaded ONLY in multi-monitor panoramic mode)
            Repeater3D {
                id: ma3WingRepeater
                model: (root.useExtracted && root.isMultiMonitor && ma3Catalog)
                    ? ma3Catalog.panoramaWingMeshes
                    : []

                Model {
                    id: wingPart
                    required property var modelData
                    position: Qt.vector3d(modelData.px, modelData.py, modelData.pz)
                    scale: Qt.vector3d(modelData.sx, modelData.sy, modelData.sz)
                    geometry: MA3MeshGeometry {
                        meshSource: wingPart.modelData.meshPath
                    }
                    materials: CustomMaterial {
                        shadingMode: CustomMaterial.Shaded
                        cullMode: Material.NoCulling
                        fragmentShader: "shaders/reef_textured.frag"
                        property TextureInput uBaseMap: TextureInput {
                            enabled: true
                            texture: Texture {
                                source: wingPart.modelData.textureUrl
                                generateMipmaps: true
                                minFilter: Texture.Linear
                                magFilter: Texture.Linear
                                mipFilter: Texture.Linear
                            }
                        }
                        property TextureInput uCausticsMap: TextureInput {
                            enabled: true
                            texture: ma3CausticsTexture
                        }
                        property real uTime: root.elapsed
                        property real uAlphaCutoff: 0.30
                        property real uAlbedoGain: wingPart.modelData.albedoGain
                        property real uCausticStrength: 0.30 * wingPart.modelData.causticScale
                    }
                }
            }

            // Starfish resting naturally on the front gravel bed between coral & giant clam
            Model {
                visible: root.useExtracted && ma3Catalog && Boolean(ma3Catalog.starfish.available)
                position: Qt.vector3d(16, -32, -8)
                eulerRotation: Qt.vector3d(26, -18, 6)
                scale: Qt.vector3d(0.56, 0.56, 0.56)
                geometry: MA3MeshGeometry {
                    meshSource: ma3Catalog && ma3Catalog.starfish.available ? ma3Catalog.starfish.meshPath : ""
                }
                materials: CustomMaterial {
                    shadingMode: CustomMaterial.Shaded
                    cullMode: Material.NoCulling
                    fragmentShader: "shaders/reef_textured.frag"
                    property TextureInput uBaseMap: TextureInput {
                        enabled: true
                        texture: Texture {
                            source: ma3Catalog && ma3Catalog.starfish.available ? ma3Catalog.starfish.textureUrl : ""
                            generateMipmaps: true
                            minFilter: Texture.Linear
                            magFilter: Texture.Linear
                            mipFilter: Texture.Linear
                        }
                    }
                    property TextureInput uCausticsMap: TextureInput {
                        enabled: true
                        texture: ma3CausticsTexture
                    }
                    property real uTime: root.elapsed
                    property real uAlphaCutoff: 0.30
                    property real uAlbedoGain: 0.96
                    property real uCausticStrength: 0.26
                }
            }

            // Shared MA3 Tropical Fish School (12 species single-screen / 20 species multi-monitor panorama)
            Repeater3D {
                id: ma3FishRepeater
                model: (root.useExtracted && ma3Catalog)
                    ? (root.isMultiMonitor ? ma3Catalog.panoramaFishList : ma3Catalog.fishList)
                    : []

                Model {
                    id: ma3FishModel
                    required property var modelData
                    position: Qt.vector3d(modelData.x, modelData.y, modelData.z)
                    scale: Qt.vector3d(modelData.scale, modelData.scale, modelData.scale)
                    geometry: MA3MeshGeometry {
                        meshSource: ma3FishModel.modelData.meshPath
                    }
                    materials: CustomMaterial {
                        shadingMode: CustomMaterial.Shaded
                        cullMode: Material.NoCulling
                        vertexShader: "shaders/fish_swim.vert"
                        fragmentShader: "shaders/fish_textured.frag"
                        property TextureInput uBaseMap: TextureInput {
                            enabled: true
                            texture: Texture {
                                source: ma3FishModel.modelData.textureUrl
                                generateMipmaps: true
                                minFilter: Texture.Linear
                                magFilter: Texture.Linear
                                mipFilter: Texture.Linear
                            }
                        }
                        property TextureInput uCausticsMap: TextureInput {
                            enabled: true
                            texture: ma3CausticsTexture
                        }
                        property real uTime: root.elapsed
                        property real uTailSpeed: ma3FishModel.modelData.tailSpeed
                        property real uTailAmp: ma3FishModel.modelData.tailAmp
                        property real uPhase: ma3FishModel.modelData.phase
                        property real uBodyHalfLen: ma3FishModel.modelData.bodyHalfLen
                    }
                }
            }
        }

        // ==================== PROCEDURAL FALLBACK (IF NOT EXTRACTED) ====================
        Node {
            visible: !root.useExtracted

            Model {
                scale: Qt.vector3d(root.isMultiMonitor ? 2.2 : 1.0, 1.0, 1.0)
                geometry: fallbackSeabedGeometry
                materials: CustomMaterial {
                    shadingMode: CustomMaterial.Shaded
                    fragmentShader: "shaders/caustics_floor.frag"
                    property real uTime: root.elapsed
                    property color uBaseColor: "#5C7678"
                    property real uCausticStrength: 1.05
                }
            }

            Repeater3D {
                model: !root.useExtracted ? (root.isMultiMonitor ? [
                    { x: -460, y: -112, z: -110, ry: 40,  sc: 1.50, col: "#DC6A56" },
                    { x: -340, y: -108, z: -185, ry: -28, sc: 1.60, col: "#3BB89E" },
                    { x: -215, y: -116, z: -115, ry: 22,  sc: 1.45, col: "#DC6A56" },
                    { x: 225,  y: -114, z: -100, ry: -35, sc: 1.55, col: "#B95BD0" },
                    { x: -135, y: -106, z: -215, ry: 64,  sc: 1.65, col: "#E8963E" },
                    { x: 145,  y: -104, z: -205, ry: -72, sc: 1.60, col: "#3BB89E" },
                    { x: 350,  y: -110, z: -170, ry: 52,  sc: 1.55, col: "#E8963E" },
                    { x: 470,  y: -112, z: -105, ry: -95, sc: 1.45, col: "#C95278" }
                ] : [
                    { x: -215, y: -116, z: -115, ry: 22,  sc: 1.45, col: "#DC6A56" },
                    { x: 225,  y: -114, z: -100, ry: -35, sc: 1.55, col: "#B95BD0" },
                    { x: -135, y: -106, z: -215, ry: 64,  sc: 1.65, col: "#E8963E" },
                    { x: 145,  y: -104, z: -205, ry: -72, sc: 1.60, col: "#3BB89E" },
                    { x: -280, y: -112, z: -20,  ry: 110, sc: 1.15, col: "#C95278" },
                    { x: 285,  y: -110, z: -10,  ry: -120, sc: 1.20, col: "#4E687A" }
                ]) : []

                Model {
                    id: fallbackReefModel
                    required property var modelData
                    position: Qt.vector3d(modelData.x, modelData.y, modelData.z)
                    eulerRotation: Qt.vector3d(0, modelData.ry, 0)
                    scale: Qt.vector3d(modelData.sc, modelData.sc, modelData.sc)
                    geometry: fallbackCoralGeometry
                    materials: CustomMaterial {
                        shadingMode: CustomMaterial.Shaded
                        fragmentShader: "shaders/caustics_floor.frag"
                        property real uTime: root.elapsed
                        property color uBaseColor: fallbackReefModel.modelData.col
                        property real uCausticStrength: 0.80
                    }
                }
            }

            Repeater3D {
                id: fallbackFishRepeater
                model: !root.useExtracted ? root.fallbackFishSpecs : []

                Model {
                    id: fallbackFishModel
                    required property var modelData
                    position: Qt.vector3d(modelData.x, modelData.y, modelData.z)
                    scale: Qt.vector3d(modelData.sc, modelData.sc, modelData.sc)
                    geometry: fallbackFishGeometry
                    materials: CustomMaterial {
                        shadingMode: CustomMaterial.Shaded
                        vertexShader: "shaders/fish_swim.vert"
                        fragmentShader: "shaders/fish_swim.frag"
                        property real uTime: root.elapsed
                        property real uTailSpeed: fallbackFishModel.modelData.ts
                        property real uTailAmp: fallbackFishModel.modelData.ta
                        property real uPhase: fallbackFishModel.modelData.ph
                        property real uBodyHalfLen: 20.0
                        property real uSpecies: fallbackFishModel.modelData.sp
                    }
                }
            }
        }

        // Single global aerated mist core ribbon at fixed world coordinates (never duplicated per screen)
        Model {
            id: bubbleMistModel
            position: root.useExtracted
                ? Qt.vector3d(-14, -22, -25.5)
                : Qt.vector3d(-26, -118, -142)
            eulerRotation: Qt.vector3d(0, root.world ? root.world.cameraYaw : 0.0, 0)
            scale: root.useExtracted
                ? Qt.vector3d(1.0, 1.0, 1.0)
                : Qt.vector3d(2.1, 2.2, 1.0)
            geometry: sharedBubbleMistGeometry
            materials: PrincipledMaterial {
                lighting: PrincipledMaterial.NoLighting
                cullMode: Material.NoCulling
                alphaMode: PrincipledMaterial.Blend
                baseColor: "#D8F4FF"
                baseColorMap: Texture {
                    textureData: sharedBubbleMistTextureData
                    magFilter: Texture.Linear
                    minFilter: Texture.Linear
                }
            }
        }

        // Single global 300-bubble camera-facing fine vertical aerator plume at fixed world coordinates
        Model {
            id: bubblePlumeModel
            position: root.useExtracted
                ? Qt.vector3d(-14, -22, -24)
                : Qt.vector3d(-26, -118, -140)
            geometry: sharedBubbleQuadGeometry
            instancing: InstanceList {
                id: bubblePlumeInstancing
                hasTransparency: true
            }
            materials: PrincipledMaterial {
                lighting: PrincipledMaterial.NoLighting
                cullMode: Material.NoCulling
                alphaMode: PrincipledMaterial.Blend
                baseColor: "#FFFFFF"
                baseColorMap: Texture {
                    textureData: sharedBubbleTextureData
                    magFilter: Texture.Linear
                    minFilter: Texture.Linear
                }
            }
        }
    }

    // Continuous panoramic precompiled .qsb volumetric sunlight rays & surface shimmer overlay
    ShaderEffect {
        anchors.fill: parent
        property real uTime: root.elapsed
        property real uAspect: root.sunbeamSpan.fullAspect
        property real uSpanOffset: root.sunbeamSpan.offset
        property real uSpanScale: root.sunbeamSpan.scale
        fragmentShader: "shaders/underwater_rays.frag.qsb"
    }
}
