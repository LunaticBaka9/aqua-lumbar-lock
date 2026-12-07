import QtQuick
import QtQuick3D
import AquaLumbar3D 1.0

Item {
    id: root

    signal renderError(string errorString)

    property real elapsed: 0.0
    property bool rhiChecked: false

    // Shared procedural 3D geometries (created once per view)
    FishGeometry { id: sharedFishGeometry }
    SeabedGeometry { id: sharedSeabedGeometry }
    CoralReefGeometry { id: sharedCoralGeometry }
    StoneMonumentGeometry { id: sharedMonumentGeometry }
    BubbleGeometry { id: sharedBubbleGeometry }

    // Reef obstacle centers (x, y, z, radius) for smooth fish avoidance
    readonly property var reefObstacles: [
        { x: 0,    y: -64, z: -145, r: 95 },
        { x: -215, y: -90, z: -115, r: 78 },
        { x: 225,  y: -88, z: -100, r: 80 },
        { x: -135, y: -95, z: -215, r: 72 },
        { x: 145,  y: -95, z: -205, r: 72 }
    ]

    // 14 diverse 3D tropical fish specs
    readonly property var fishInitialSpecs: [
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
        { sp: 5, sc: 0.64, x: -42,  y: 44,  z: -56,  vx: 68,  vy: -2,  vz: 6,   ts: 11.8, ta: 4.1, ph: 1.4 },
        { sp: 5, sc: 0.66, x: -64,  y: 56,  z: -48,  vx: 65,  vy: 3,   vz: 4,   ts: 11.2, ta: 4.2, ph: 2.5 },
        { sp: 5, sc: 0.62, x: -30,  y: 62,  z: -68,  vx: 64,  vy: -1,  vz: 7,   ts: 12.0, ta: 4.0, ph: 3.6 }
    ]

    // Mutable runtime arrays for fish and bubbles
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
        var fs = []
        for (var i = 0; i < fishInitialSpecs.length; ++i) {
            var s = fishInitialSpecs[i]
            fs.push({
                x: s.x, y: s.y, z: s.z,
                vx: s.vx, vy: s.vy, vz: s.vz,
                yaw: Math.atan2(s.vx, s.vz) * 180.0 / Math.PI,
                pitch: 0.0,
                roll: 0.0
            })
        }
        fishState = fs

        var vents = [
            { x: -215, z: -110 },
            { x: -95,  z: -155 },
            { x: 10,   z: -140 },
            { x: 135,  z: -165 },
            { x: 225,  z: -95  }
        ]
        var bs = []
        for (var b = 0; b < 54; ++b) {
            var v = vents[b % vents.length]
            var pseudo = Math.sin(b * 12.9898) * 43758.5453
            var frac = pseudo - Math.floor(pseudo)
            var frac2 = (Math.sin((b + 7) * 78.233) * 19341.23) % 1
            if (frac2 < 0) frac2 += 1
            bs.push({
                bx: v.x + (frac - 0.5) * 48.0,
                y: -115.0 + frac2 * 265.0,
                bz: v.z + (frac2 - 0.5) * 42.0,
                speed: 26.0 + (b % 5) * 8.5,
                radius: 1.5 + (b % 4) * 0.95,
                wobbleAmp: 4.5 + (b % 3) * 2.5,
                wobbleFreq: 1.6 + (b % 4) * 0.45,
                phase: b * 0.73
            })
        }
        bubbleState = bs
    }

    function stepSimulation(dt) {
        elapsed += dt

        // 1. Update 3D fish school with boundary steering & reef obstacle avoidance
        var fs = fishState
        for (var i = 0; i < fs.length; ++i) {
            var f = fs[i]
            var spec = fishInitialSpecs[i]

            // Gentle organic wander
            var ax = Math.sin(elapsed * 0.45 + spec.ph * 2.1) * 10.0
            var ay = Math.cos(elapsed * 0.62 + spec.ph * 1.7) * 7.5
            var az = Math.sin(elapsed * 0.38 + spec.ph * 1.3) * 9.0

            // Soft tank walls
            if (f.x > 235) ax -= (f.x - 235) * 1.6
            if (f.x < -235) ax += (-235 - f.x) * 1.6
            if (f.y > 96) ay -= (f.y - 96) * 1.8
            if (f.y < -68) ay += (-68 - f.y) * 2.0
            if (f.z > 78) az -= (f.z - 78) * 1.9
            if (f.z < -205) az += (-205 - f.z) * 1.7

            // Obstacle avoidance around stone monument & coral reefs
            for (var o = 0; o < reefObstacles.length; ++o) {
                var obs = reefObstacles[o]
                var dx = f.x - obs.x
                var dy = f.y - obs.y
                var dz = f.z - obs.z
                var dist = Math.sqrt(dx * dx + dy * dy + dz * dz)
                if (dist > 1.0 && dist < obs.r) {
                    var push = (obs.r - dist) * 2.2 / dist
                    ax += dx * push
                    ay += Math.max(0.0, dy) * push * 0.8 + 12.0
                    az += dz * push
                }
            }

            f.vx += ax * dt
            f.vy += ay * dt
            f.vz += az * dt

            // Clamp speed into natural tropical cruising range
            var speed = Math.sqrt(f.vx * f.vx + f.vy * f.vy + f.vz * f.vz)
            var minSpd = spec.sp === 5 ? 52.0 : 34.0
            var maxSpd = spec.sp === 5 ? 78.0 : 66.0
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
            f.yaw += yawDelta * Math.min(1.0, dt * 4.5)

            var horiz = Math.max(1.0, Math.sqrt(f.vx * f.vx + f.vz * f.vz))
            var targetPitch = -Math.atan2(f.vy, horiz) * 180.0 / Math.PI
            f.pitch += (targetPitch - f.pitch) * Math.min(1.0, dt * 4.0)
            var targetRoll = Math.max(-18.0, Math.min(18.0, -yawDelta * 0.45))
            f.roll += (targetRoll - f.roll) * Math.min(1.0, dt * 5.0)

            var fishNode = fishRepeater.objectAt(i)
            if (fishNode) {
                fishNode.position = Qt.vector3d(f.x, f.y, f.z)
                fishNode.eulerRotation = Qt.vector3d(f.pitch, f.yaw, f.roll)
            }
        }

        // 2. Update instanced 3D rising bubbles
        var bs = bubbleState
        for (var b = 0; b < bs.length; ++b) {
            var bub = bs[b]
            bub.y += bub.speed * dt
            if (bub.y > 155.0) {
                bub.y = -118.0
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

    // Main 3D Aquarium Viewport
    View3D {
        id: view3d
        anchors.fill: parent

        environment: SceneEnvironment {
            backgroundMode: SceneEnvironment.Color
            clearColor: "#03264F"
            antialiasingMode: SceneEnvironment.MSAA
            antialiasingQuality: SceneEnvironment.Medium
            fog: Fog {
                enabled: true
                color: "#032B59"
                depthEnabled: true
                depthNear: 165
                depthFar: 980
                depthCurve: 1.15
            }
        }

        PerspectiveCamera {
            id: mainCamera
            position: Qt.vector3d(
                Math.sin(root.elapsed * 0.14) * 14.0,
                14.0 + Math.cos(root.elapsed * 0.18) * 3.5,
                345.0
            )
            eulerRotation: Qt.vector3d(-4.0, Math.sin(root.elapsed * 0.10) * 1.4, 0.0)
            clipNear: 10
            clipFar: 1800
            fieldOfView: 48
        }

        // Overhead underwater sunlight
        DirectionalLight {
            eulerRotation: Qt.vector3d(-58, -22, 0)
            color: "#C4F2FF"
            brightness: 1.45
            ambientColor: "#14497B"
        }

        // Subtle cyan seabed bounce light
        PointLight {
            position: Qt.vector3d(0, -35, 90)
            color: "#2CA6DC"
            brightness: 0.75
            quadraticFade: 0.0002
        }

        // 3D Sandy Seabed with animated caustics
        Model {
            geometry: sharedSeabedGeometry
            materials: CustomMaterial {
                shadingMode: CustomMaterial.Shaded
                fragmentShader: "shaders/caustics_floor.frag"
                property real uTime: root.elapsed
                property color uBaseColor: "#5C7678"
                property real uCausticStrength: 1.05
            }
        }

        // 3D Submerged Stone Monument centerpiece
        Model {
            position: Qt.vector3d(0, -64, -145)
            eulerRotation: Qt.vector3d(0, 4, 0)
            geometry: sharedMonumentGeometry
            materials: CustomMaterial {
                shadingMode: CustomMaterial.Shaded
                fragmentShader: "shaders/caustics_floor.frag"
                property real uTime: root.elapsed
                property color uBaseColor: "#485E6E"
                property real uCausticStrength: 0.75
            }
        }

        // 3D Coral Reef Clusters around tank perimeter & depth layers
        Repeater3D {
            model: [
                { x: -215, y: -116, z: -115, ry: 22,  sc: 1.45, col: "#DC6A56" },
                { x: 225,  y: -114, z: -100, ry: -35, sc: 1.55, col: "#B95BD0" },
                { x: -135, y: -106, z: -215, ry: 64,  sc: 1.65, col: "#E8963E" },
                { x: 145,  y: -104, z: -205, ry: -72, sc: 1.60, col: "#3BB89E" },
                { x: -280, y: -112, z: -20,  ry: 110, sc: 1.15, col: "#C95278" },
                { x: 285,  y: -110, z: -10,  ry: -120, sc: 1.20, col: "#4E687A" }
            ]

            Model {
                id: reefModel
                required property var modelData
                position: Qt.vector3d(modelData.x, modelData.y, modelData.z)
                eulerRotation: Qt.vector3d(0, modelData.ry, 0)
                scale: Qt.vector3d(modelData.sc, modelData.sc, modelData.sc)
                geometry: sharedCoralGeometry
                materials: CustomMaterial {
                    shadingMode: CustomMaterial.Shaded
                    fragmentShader: "shaders/caustics_floor.frag"
                    property real uTime: root.elapsed
                    property color uBaseColor: reefModel.modelData.col
                    property real uCausticStrength: 0.80
                }
            }
        }

        // 14 Autonomous 3D Tropical Fish with GPU vertex sinusoidal tail wagging
        Repeater3D {
            id: fishRepeater
            model: root.fishInitialSpecs

            Model {
                id: fishModel
                required property var modelData
                position: Qt.vector3d(modelData.x, modelData.y, modelData.z)
                scale: Qt.vector3d(modelData.sc, modelData.sc, modelData.sc)
                geometry: sharedFishGeometry
                materials: CustomMaterial {
                    shadingMode: CustomMaterial.Shaded
                    vertexShader: "shaders/fish_swim.vert"
                    fragmentShader: "shaders/fish_swim.frag"
                    property real uTime: root.elapsed
                    property real uTailSpeed: fishModel.modelData.ts
                    property real uTailAmp: fishModel.modelData.ta
                    property real uPhase: fishModel.modelData.ph
                    property real uBodyHalfLen: 20.0
                    property real uSpecies: fishModel.modelData.sp
                }
            }
        }

        // Instanced 3D Rising Bubbles (single instanced draw call via QQuick3DInstancing)
        Model {
            geometry: sharedBubbleGeometry
            instancing: InstanceList {
                id: bubbleInstanceList
                instances: [
                    InstanceListEntry { position: Qt.vector3d(-215, -90, -110); scale: Qt.vector3d(2.0, 2.0, 2.0) },
                    InstanceListEntry { position: Qt.vector3d(-95,  -40, -155); scale: Qt.vector3d(2.6, 2.6, 2.6) },
                    InstanceListEntry { position: Qt.vector3d(10,    10, -140); scale: Qt.vector3d(1.8, 1.8, 1.8) },
                    InstanceListEntry { position: Qt.vector3d(135,   55, -165); scale: Qt.vector3d(3.0, 3.0, 3.0) },
                    InstanceListEntry { position: Qt.vector3d(225,   95, -95);  scale: Qt.vector3d(2.2, 2.2, 2.2) },
                    InstanceListEntry { position: Qt.vector3d(-200, -10, -100); scale: Qt.vector3d(2.8, 2.8, 2.8) },
                    InstanceListEntry { position: Qt.vector3d(-85,   30, -148); scale: Qt.vector3d(1.7, 1.7, 1.7) },
                    InstanceListEntry { position: Qt.vector3d(22,   -70, -132); scale: Qt.vector3d(2.4, 2.4, 2.4) },
                    InstanceListEntry { position: Qt.vector3d(145,  -20, -158); scale: Qt.vector3d(1.9, 1.9, 1.9) },
                    InstanceListEntry { position: Qt.vector3d(210,   40, -88);  scale: Qt.vector3d(3.2, 3.2, 3.2) },
                    InstanceListEntry { position: Qt.vector3d(-225,  60, -118); scale: Qt.vector3d(1.6, 1.6, 1.6) },
                    InstanceListEntry { position: Qt.vector3d(-105,  88, -162); scale: Qt.vector3d(2.5, 2.5, 2.5) },
                    InstanceListEntry { position: Qt.vector3d(0,    120, -145); scale: Qt.vector3d(2.1, 2.1, 2.1) },
                    InstanceListEntry { position: Qt.vector3d(125,  -85, -172); scale: Qt.vector3d(2.7, 2.7, 2.7) },
                    InstanceListEntry { position: Qt.vector3d(235,  -50, -102); scale: Qt.vector3d(1.8, 1.8, 1.8) },
                    InstanceListEntry { position: Qt.vector3d(-208,  15, -106); scale: Qt.vector3d(2.9, 2.9, 2.9) },
                    InstanceListEntry { position: Qt.vector3d(-90,  -95, -150); scale: Qt.vector3d(2.0, 2.0, 2.0) },
                    InstanceListEntry { position: Qt.vector3d(18,    45, -136); scale: Qt.vector3d(3.1, 3.1, 3.1) },
                    InstanceListEntry { position: Qt.vector3d(140,   92, -160); scale: Qt.vector3d(1.7, 1.7, 1.7) },
                    InstanceListEntry { position: Qt.vector3d(220,  130, -90);  scale: Qt.vector3d(2.4, 2.4, 2.4) },
                    InstanceListEntry { position: Qt.vector3d(-220, -60, -115); scale: Qt.vector3d(2.2, 2.2, 2.2) },
                    InstanceListEntry { position: Qt.vector3d(-100,  -5, -158); scale: Qt.vector3d(2.8, 2.8, 2.8) },
                    InstanceListEntry { position: Qt.vector3d(5,    -35, -142); scale: Qt.vector3d(1.6, 1.6, 1.6) },
                    InstanceListEntry { position: Qt.vector3d(130,   20, -168); scale: Qt.vector3d(2.5, 2.5, 2.5) },
                    InstanceListEntry { position: Qt.vector3d(230,   72, -98);  scale: Qt.vector3d(2.0, 2.0, 2.0) },
                    InstanceListEntry { position: Qt.vector3d(-212, 108, -112); scale: Qt.vector3d(3.0, 3.0, 3.0) },
                    InstanceListEntry { position: Qt.vector3d(-92,   62, -152); scale: Qt.vector3d(1.8, 1.8, 1.8) },
                    InstanceListEntry { position: Qt.vector3d(14,    82, -138); scale: Qt.vector3d(2.6, 2.6, 2.6) },
                    InstanceListEntry { position: Qt.vector3d(138,  -55, -164); scale: Qt.vector3d(2.1, 2.1, 2.1) },
                    InstanceListEntry { position: Qt.vector3d(218,  -15, -92);  scale: Qt.vector3d(2.9, 2.9, 2.9) },
                    InstanceListEntry { position: Qt.vector3d(-228,  35, -120); scale: Qt.vector3d(1.7, 1.7, 1.7) },
                    InstanceListEntry { position: Qt.vector3d(-108, -75, -165); scale: Qt.vector3d(2.3, 2.3, 2.3) },
                    InstanceListEntry { position: Qt.vector3d(-2,   -102,-146); scale: Qt.vector3d(2.7, 2.7, 2.7) },
                    InstanceListEntry { position: Qt.vector3d(122,  112, -170); scale: Qt.vector3d(1.9, 1.9, 1.9) },
                    InstanceListEntry { position: Qt.vector3d(238,  -88, -105); scale: Qt.vector3d(2.5, 2.5, 2.5) },
                    InstanceListEntry { position: Qt.vector3d(-205, -25, -104); scale: Qt.vector3d(2.1, 2.1, 2.1) },
                    InstanceListEntry { position: Qt.vector3d(-88,  125, -149); scale: Qt.vector3d(2.8, 2.8, 2.8) },
                    InstanceListEntry { position: Qt.vector3d(20,   -12, -134); scale: Qt.vector3d(1.6, 1.6, 1.6) },
                    InstanceListEntry { position: Qt.vector3d(148,   38, -156); scale: Qt.vector3d(2.4, 2.4, 2.4) },
                    InstanceListEntry { position: Qt.vector3d(214,   98, -86);  scale: Qt.vector3d(2.0, 2.0, 2.0) },
                    InstanceListEntry { position: Qt.vector3d(-218,  78, -114); scale: Qt.vector3d(3.1, 3.1, 3.1) },
                    InstanceListEntry { position: Qt.vector3d(-98,   18, -156); scale: Qt.vector3d(1.8, 1.8, 1.8) },
                    InstanceListEntry { position: Qt.vector3d(8,     58, -141); scale: Qt.vector3d(2.6, 2.6, 2.6) },
                    InstanceListEntry { position: Qt.vector3d(132,  -30, -166); scale: Qt.vector3d(2.2, 2.2, 2.2) },
                    InstanceListEntry { position: Qt.vector3d(226,   12, -96);  scale: Qt.vector3d(2.7, 2.7, 2.7) },
                    InstanceListEntry { position: Qt.vector3d(-210, -105,-108); scale: Qt.vector3d(1.7, 1.7, 1.7) },
                    InstanceListEntry { position: Qt.vector3d(-94,  -48, -154); scale: Qt.vector3d(2.4, 2.4, 2.4) },
                    InstanceListEntry { position: Qt.vector3d(12,   138, -139); scale: Qt.vector3d(2.0, 2.0, 2.0) },
                    InstanceListEntry { position: Qt.vector3d(142,   70, -162); scale: Qt.vector3d(2.9, 2.9, 2.9) },
                    InstanceListEntry { position: Qt.vector3d(222,  -66, -94);  scale: Qt.vector3d(1.8, 1.8, 1.8) },
                    InstanceListEntry { position: Qt.vector3d(-224,   2, -116); scale: Qt.vector3d(2.5, 2.5, 2.5) },
                    InstanceListEntry { position: Qt.vector3d(-102, 102, -160); scale: Qt.vector3d(2.1, 2.1, 2.1) },
                    InstanceListEntry { position: Qt.vector3d(4,    -62, -144); scale: Qt.vector3d(2.8, 2.8, 2.8) },
                    InstanceListEntry { position: Qt.vector3d(128,    4, -169); scale: Qt.vector3d(1.9, 1.9, 1.9) }
                ]
            }
            materials: PrincipledMaterial {
                baseColor: "#C8F6FF"
                opacity: 0.42
                roughness: 0.05
                metalness: 0.1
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
