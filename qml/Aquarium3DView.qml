import QtQuick
import QtQuick3D
import AquaLumbar3D 1.0

Item {
    id: root

    signal renderError(string errorString)

    property real elapsed: 0.0
    property bool rhiChecked: false

    // Extracted Marine Aquarium 3 asset catalog (meshes + textures + fish presets)
    MA3AssetCatalog { id: ma3Catalog }
    readonly property bool useExtracted: ma3Catalog.hasExtractedAssets

    // Shared geometries
    BubbleGeometry { id: sharedBubbleGeometry }
    FishGeometry { id: fallbackFishGeometry }
    SeabedGeometry { id: fallbackSeabedGeometry }
    CoralReefGeometry { id: fallbackCoralGeometry }

    // Reef obstacle spheres for natural fish avoidance
    readonly property var ma3Obstacles: [
        { x: -42,  y: -12, z: -32, r: 34 },
        { x: 28,   y: 26,  z: -52, r: 34 },
        { x: 118,  y: -10, z: -42, r: 36 },
        { x: -148, y: -6,  z: -56, r: 34 }
    ]

    readonly property var fallbackObstacles: [
        { x: -215, y: -90, z: -115, r: 78 },
        { x: 225,  y: -88, z: -100, r: 80 },
        { x: -135, y: -95, z: -215, r: 72 },
        { x: 145,  y: -95, z: -205, r: 72 }
    ]

    // Fallback procedural fish presets (only used when assets/extracted/ is absent)
    readonly property var fallbackFishSpecs: [
        { sp: 3, sc: 1.55, x: -120, y: 24,  z: 18,   vx: 54,  vy: 3,   vz: -8,  ts: 7.5, ta: 4.8, ph: 0.2 },
        { sp: 1, sc: 1.40, x: 140,  y: 42,  z: 5,    vx: -62, vy: -4,  vz: 10,  ts: 8.4, ta: 4.5, ph: 1.1 },
        { sp: 0, sc: 1.15, x: -45,  y: -8,  z: 48,   vx: 46,  vy: 5,   vz: -6,  ts: 9.0, ta: 5.0, ph: 2.3 },
        { sp: 0, sc: 0.96, x: -82,  y: -22, z: 32,   vx: 44,  vy: -3,  vz: 8,   ts: 9.4, ta: 4.8, ph: 3.1 },
        { sp: 2, sc: 1.32, x: 175,  y: 8,   z: -24,  vx: -55, vy: 4,   vz: 12,  ts: 8.0, ta: 4.6, ph: 4.0 },
        { sp: 4, sc: 1.18, x: -165, y: -32, z: -10,  vx: 50,  vy: 6,   vz: -10, ts: 8.8, ta: 4.9, ph: 4.9 },
        { sp: 1, sc: 1.08, x: 55,   y: 66,  z: -85,  vx: -48, vy: -2,  vz: -14, ts: 7.8, ta: 4.4, ph: 5.4 },
        { sp: 2, sc: 1.02, x: -195, y: 58,  z: -115, vx: 45,  vy: -5,  vz: 14,  ts: 7.6, ta: 4.3, ph: 0.8 },
        { sp: 3, sc: 1.12, x: 95,   y: 12,  z: -145, vx: -42, vy: 4,   vz: 11,  ts: 7.2, ta: 4.5, ph: 1.9 },
        { sp: 4, sc: 1.04, x: 180,  y: -28, z: -90,  vx: -48, vy: 3,   vz: -9,  ts: 8.6, ta: 4.7, ph: 2.7 },
        { sp: 5, sc: 0.68, x: -20,  y: 52,  z: -42,  vx: 66,  vy: 2,   vz: 5,   ts: 11.5, ta: 4.2, ph: 0.4 },
        { sp: 5, sc: 0.64, x: -42,  y: 44,  z: -56,  vx: 68,  vy: -2,  vz: 6,   ts: 11.8, ta: 4.1, ph: 1.4 }
    ]

    // Mutable runtime simulation state
    property var fishState: []
    property var bubbleState: []

    Component.onCompleted: {
        initSimulation()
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

    function initSimulation() {
        var specs = useExtracted ? ma3Catalog.fishList : fallbackFishSpecs
        var fs = []
        for (var i = 0; i < specs.length; ++i) {
            var s = specs[i]
            fs.push({
                x: s.x,
                y: s.y,
                z: s.z,
                vx: s.vx,
                vy: s.vy,
                vz: s.vz,
                phase: useExtracted ? s.phase : s.ph,
                isSmall: useExtracted ? (s.species === "blue_damselfish" || s.species === "royal_gramma") : (s.sp === 5),
                yaw: Math.atan2(s.vx, s.vz) * 180.0 / Math.PI,
                pitch: 0.0,
                roll: 0.0
            })
        }
        fishState = fs

        var vents = useExtracted ? [
            { x: -112, z: -36 },
            { x: -34,  z: -42 },
            { x: 46,   z: -32 },
            { x: 132,  z: -36 }
        ] : [
            { x: -215, z: -110 },
            { x: -95,  z: -155 },
            { x: 10,   z: -140 },
            { x: 135,  z: -165 },
            { x: 225,  z: -95  }
        ]
        var bs = []
        var yMin = useExtracted ? -32.0 : -115.0
        var ySpan = useExtracted ? 128.0 : 265.0
        var spread = useExtracted ? 22.0 : 48.0
        var speedBase = useExtracted ? 13.0 : 26.0
        var speedStep = useExtracted ? 4.2 : 8.5
        var radBase = useExtracted ? 0.65 : 1.5
        var radStep = useExtracted ? 0.32 : 0.95
        var wobBase = useExtracted ? 1.8 : 4.5
        var wobStep = useExtracted ? 0.9 : 2.5

        for (var b = 0; b < 54; ++b) {
            var v = vents[b % vents.length]
            var pseudo = Math.sin(b * 12.9898) * 43758.5453
            var frac = pseudo - Math.floor(pseudo)
            var frac2 = (Math.sin((b + 7) * 78.233) * 19341.23) % 1
            if (frac2 < 0) frac2 += 1
            var rad = radBase + (b % 4) * radStep
            bs.push({
                bx: v.x + (frac - 0.5) * spread,
                y: yMin + frac2 * ySpan,
                bz: v.z + (frac2 - 0.5) * spread,
                speed: speedBase + (b % 5) * speedStep,
                radius: rad,
                wobbleAmp: wobBase + (b % 3) * wobStep,
                wobbleFreq: 1.6 + (b % 4) * 0.45,
                phase: b * 0.73
            })
            var entry = bubbleInstanceList.instances[b]
            if (entry) {
                entry.scale = Qt.vector3d(rad, rad, rad)
                entry.position = Qt.vector3d(bs[b].bx, bs[b].y, bs[b].bz)
            }
        }
        bubbleState = bs
    }

    function stepSimulation(dt) {
        elapsed += dt

        var fs = fishState
        var obstacles = useExtracted ? ma3Obstacles : fallbackObstacles
        var activeRepeater = useExtracted ? ma3FishRepeater : fallbackFishRepeater

        var xBound = useExtracted ? 136.0 : 235.0
        var yTop = useExtracted ? 58.0 : 96.0
        var yBot = useExtracted ? -12.0 : -68.0
        var zFront = useExtracted ? 40.0 : 78.0
        var zBack = useExtracted ? -32.0 : -205.0
        var wanderScale = useExtracted ? 4.8 : 10.0
        var sepRadius = useExtracted ? 24.0 : 42.0

        // 1. Update 3D fish school with gentle wandering, separation & reef avoidance
        for (var i = 0; i < fs.length; ++i) {
            var f = fs[i]

            var ax = Math.sin(elapsed * 0.42 + f.phase * 2.1) * wanderScale
            var ay = Math.cos(elapsed * 0.58 + f.phase * 1.7) * (wanderScale * 0.65)
            var az = Math.sin(elapsed * 0.36 + f.phase * 1.3) * (wanderScale * 0.75)

            // Soft tank boundaries so fish always glide smoothly across the viewing window
            if (f.x > xBound) ax -= (f.x - xBound) * 1.35
            if (f.x < -xBound) ax += (-xBound - f.x) * 1.35
            if (f.y > yTop) ay -= (f.y - yTop) * 1.55
            if (f.y < yBot) ay += (yBot - f.y) * 1.85
            if (f.z > zFront) az -= (f.z - zFront) * 1.75
            if (f.z < zBack) az += (zBack - f.z) * 1.65

            // Reef obstacle avoidance
            for (var o = 0; o < obstacles.length; ++o) {
                var obs = obstacles[o]
                var dx = f.x - obs.x
                var dy = f.y - obs.y
                var dz = f.z - obs.z
                var dist = Math.sqrt(dx * dx + dy * dy + dz * dz)
                if (dist > 0.5 && dist < obs.r) {
                    var push = (obs.r - dist) * 1.8 / dist
                    ax += dx * push
                    ay += Math.max(0.0, dy) * push * 0.7 + 6.0
                    az += dz * push
                }
            }

            // Gentle inter-fish separation so species spread organically across the tank
            for (var j = 0; j < fs.length; ++j) {
                if (i === j) continue
                var other = fs[j]
                var sdx = f.x - other.x
                var sdy = f.y - other.y
                var sdz = f.z - other.z
                var sdist = Math.sqrt(sdx * sdx + sdy * sdy + sdz * sdz)
                if (sdist > 0.5 && sdist < sepRadius) {
                    var spush = (sepRadius - sdist) * 0.85 / sdist
                    ax += sdx * spush
                    ay += sdy * spush * 0.6
                    az += sdz * spush
                }
            }

            f.vx += ax * dt
            f.vy += ay * dt
            f.vz += az * dt

            // Keep vertical swim angle calm and natural
            var maxVy = useExtracted ? 7.5 : 18.0
            if (f.vy > maxVy) f.vy = maxVy
            if (f.vy < -maxVy) f.vy = -maxVy

            var speed = Math.sqrt(f.vx * f.vx + f.vy * f.vy + f.vz * f.vz)
            var minSpd = useExtracted ? (f.isSmall ? 18.0 : 13.5) : (f.isSmall ? 52.0 : 34.0)
            var maxSpd = useExtracted ? (f.isSmall ? 28.0 : 23.5) : (f.isSmall ? 78.0 : 66.0)
            if (speed < minSpd && speed > 0.01) {
                var sMin = minSpd / speed
                f.vx *= sMin; f.vy *= sMin; f.vz *= sMin
            } else if (speed > maxSpd) {
                var sMax = maxSpd / speed
                f.vx *= sMax; f.vy *= sMax; f.vz *= sMax
            }

            f.x += f.vx * dt
            f.y += f.vy * dt
            f.z += f.vz * dt

            var targetYaw = Math.atan2(f.vx, f.vz) * 180.0 / Math.PI
            var yawDelta = targetYaw - f.yaw
            while (yawDelta > 180.0) yawDelta -= 360.0
            while (yawDelta < -180.0) yawDelta += 360.0
            f.yaw += yawDelta * Math.min(1.0, dt * 3.8)

            var horiz = Math.max(1.0, Math.sqrt(f.vx * f.vx + f.vz * f.vz))
            var targetPitch = -Math.atan2(f.vy, horiz) * 180.0 / Math.PI
            f.pitch += (targetPitch - f.pitch) * Math.min(1.0, dt * 3.5)
            var targetRoll = Math.max(-14.0, Math.min(14.0, -yawDelta * 0.35))
            f.roll += (targetRoll - f.roll) * Math.min(1.0, dt * 4.5)

            var fishNode = activeRepeater.objectAt(i)
            if (fishNode) {
                fishNode.position = Qt.vector3d(f.x, f.y, f.z)
                fishNode.eulerRotation = Qt.vector3d(f.pitch, f.yaw, f.roll)
            }
        }

        // 2. Update instanced 3D rising bubbles
        var bs = bubbleState
        var bubTop = useExtracted ? 96.0 : 155.0
        var bubBot = useExtracted ? -34.0 : -118.0
        for (var b = 0; b < bs.length; ++b) {
            var bub = bs[b]
            bub.y += bub.speed * dt
            if (bub.y > bubTop) {
                bub.y = bubBot
            }
            var bx = bub.bx + Math.sin(elapsed * bub.wobbleFreq + bub.phase) * bub.wobbleAmp
            var bz = bub.bz + Math.cos(elapsed * bub.wobbleFreq * 0.8 + bub.phase) * bub.wobbleAmp * 0.6
            var entry = bubbleInstanceList.instances[b]
            if (entry) {
                entry.position = Qt.vector3d(bx, bub.y, bz)
            }
        }
    }

    Timer {
        interval: 33
        repeat: true
        running: root.visible && !root.rhiChecked
        onTriggered: {
            root.checkRhiSupport()
            root.stepSimulation(0.033)
        }
    }

    // Authentic Marine Aquarium deep-ocean vertical water gradient backdrop
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.00; color: "#156EB8" }
            GradientStop { position: 0.28; color: "#0B4D92" }
            GradientStop { position: 0.68; color: "#042E63" }
            GradientStop { position: 1.00; color: "#02183B" }
        }
    }

    // Main 3D Aquarium Viewport
    View3D {
        id: view3d
        anchors.fill: parent

        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Transparent
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.Medium
            fog: Fog {
                enabled: true
                color: "#083D74"
                depthEnabled: true
                depthNear: root.useExtracted ? 275 : 165
                depthFar: root.useExtracted ? 540 : 980
                depthCurve: 1.1
            }
        }

        PerspectiveCamera {
            id: mainCamera
            position: root.useExtracted
                ? Qt.vector3d(
                    Math.sin(root.elapsed * 0.085) * 44.0,
                    20.0 + Math.cos(root.elapsed * 0.14) * 1.5,
                    248.0
                )
                : Qt.vector3d(
                    Math.sin(root.elapsed * 0.14) * 14.0,
                    14.0 + Math.cos(root.elapsed * 0.18) * 3.5,
                    345.0
                )
            eulerRotation: root.useExtracted
                ? Qt.vector3d(0.0, Math.sin(root.elapsed * 0.085) * -1.8, 0.0)
                : Qt.vector3d(-4.0, Math.sin(root.elapsed * 0.10) * 1.4, 0.0)
            clipNear: 15
            clipFar: 1800
            fieldOfView: root.useExtracted ? 27 : 48
        }

        // Overhead underwater aquarium sunlight
        DirectionalLight {
            eulerRotation: Qt.vector3d(-52, -16, 0)
            color: "#DFF8FF"
            brightness: root.useExtracted ? 1.55 : 1.45
            ambientColor: root.useExtracted ? "#3A79AE" : "#14497B"
        }

        // Front gentle glass bounce light so fish colors & coral crevices pop crisply
        DirectionalLight {
            eulerRotation: Qt.vector3d(-10, 18, 0)
            color: "#9ADBF8"
            brightness: root.useExtracted ? 0.58 : 0.35
        }

        // Shared animated lightplay caustics texture (extracted from LIGHTPLAY.DDS)
        Texture {
            id: ma3CausticsTexture
            source: ma3Catalog.causticsTextureUrl
            tilingModeHorizontal: Texture.Repeat
            tilingModeVertical: Texture.Repeat
            generateMipmaps: true
            mipFilter: Texture.Linear
        }

        // ==================== EXTRACTED MA3 REEF & FISH SCENE ====================
        Node {
            visible: root.useExtracted

            // Full 34-mesh coral reef tank (gravel floor, cave, elkhorn, corals, anemones, sea fans, clam)
            Repeater3D {
                id: ma3TankRepeater
                model: root.useExtracted ? ma3Catalog.tankMeshes : []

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
                                mipFilter: Texture.Linear
                            }
                        }
                        property TextureInput uCausticsMap: TextureInput {
                            enabled: true
                            texture: ma3CausticsTexture
                        }
                        property real uTime: root.elapsed
                        property real uAlphaCutoff: 0.30
                        property real uCausticStrength: 0.92
                    }
                }
            }

            // Starfish resting naturally on the front gravel bed between coral & giant clam
            Model {
                visible: root.useExtracted && Boolean(ma3Catalog.starfish.available)
                position: Qt.vector3d(16, -32, -8)
                eulerRotation: Qt.vector3d(26, -18, 6)
                scale: Qt.vector3d(0.56, 0.56, 0.56)
                geometry: MA3MeshGeometry {
                    meshSource: ma3Catalog.starfish.available ? ma3Catalog.starfish.meshPath : ""
                }
                materials: CustomMaterial {
                    shadingMode: CustomMaterial.Shaded
                    cullMode: Material.NoCulling
                    fragmentShader: "shaders/reef_textured.frag"
                    property TextureInput uBaseMap: TextureInput {
                        enabled: true
                        texture: Texture {
                            source: ma3Catalog.starfish.available ? ma3Catalog.starfish.textureUrl : ""
                            generateMipmaps: true
                            mipFilter: Texture.Linear
                        }
                    }
                    property TextureInput uCausticsMap: TextureInput {
                        enabled: true
                        texture: ma3CausticsTexture
                    }
                    property real uTime: root.elapsed
                    property real uAlphaCutoff: 0.30
                    property real uCausticStrength: 0.85
                }
            }

            // 12 Authentic MA3 3D Tropical Fish with sinusoidal tail wagging & original textures
            Repeater3D {
                id: ma3FishRepeater
                model: root.useExtracted ? ma3Catalog.fishList : []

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
                model: !root.useExtracted ? [
                    { x: -215, y: -116, z: -115, ry: 22,  sc: 1.45, col: "#DC6A56" },
                    { x: 225,  y: -114, z: -100, ry: -35, sc: 1.55, col: "#B95BD0" },
                    { x: -135, y: -106, z: -215, ry: 64,  sc: 1.65, col: "#E8963E" },
                    { x: 145,  y: -104, z: -205, ry: -72, sc: 1.60, col: "#3BB89E" },
                    { x: -280, y: -112, z: -20,  ry: 110, sc: 1.15, col: "#C95278" },
                    { x: 285,  y: -110, z: -10,  ry: -120, sc: 1.20, col: "#4E687A" }
                ] : []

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

        // Instanced 3D Rising Bubbles (single GPU instanced draw call)
        Model {
            geometry: sharedBubbleGeometry
            instancing: InstanceList {
                id: bubbleInstanceList
                instances: [
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {},
                    InstanceListEntry {}, InstanceListEntry {}, InstanceListEntry {}
                ]
            }
            materials: PrincipledMaterial {
                baseColor: "#D6FAFF"
                opacity: 0.45
                roughness: 0.04
                metalness: 0.08
                specularAmount: 1.0
                lighting: PrincipledMaterial.FragmentLighting
            }
        }
    }

    // Precompiled .qsb Volumetric Sunlight Rays & Surface Shimmer Overlay
    ShaderEffect {
        anchors.fill: parent
        property real uTime: root.elapsed
        property real uAspect: width / Math.max(height, 1.0)
        fragmentShader: "shaders/underwater_rays.frag.qsb"
    }
}
