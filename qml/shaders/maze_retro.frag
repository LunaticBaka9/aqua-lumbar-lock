// Retro 1990s OpenGL 3D Maze fragment shader:
// - Crisp nearest-neighbor sRGB->linear decode (no washed-out fluorescent look)
// - Strong N/S vs E/W wall orientation contrast for crisp 90-degree corners
// - Wall/floor/ceiling seam fake-AO (UV seam + baked per-vertex adjacency AO in UV1.x)
// - Moody corridor distance falloff + warm exit-trophy glow spill

void MAIN()
{
    vec4 tex = texture(uBaseMap, UV0);
    // Decode sRGB texture bytes to linear space so deep bricks, stone, and dark wood stay rich
    vec3 linTex = pow(max(tex.rgb, vec3(0.0)), vec3(2.2));

    vec3 nWorld = normalize(VAR_WORLD_NORMAL);
    float orientShade = 1.0;
    float contactAO = clamp(UV1.x, 0.30, 1.0);

    if (uLayerKind < 0.5) {
        // Walls: deliberately separate N/S vs E/W wall brightness so every 90-deg corner pops
        float nsWeight = abs(nWorld.z);
        orientShade = mix(0.45, 1.00, nsWeight);

        // Floor & ceiling seam darkening (fake baseboard/crown AO) + vertical corner crease
        float vEdge = min(UV0.y, 1.0 - UV0.y);
        float seamAO = mix(0.48, 1.0, smoothstep(0.0, 0.17, vEdge));
        float hEdge = min(UV0.x, 1.0 - UV0.x);
        float cornerAO = mix(0.76, 1.0, smoothstep(0.0, 0.09, hEdge));
        contactAO *= seamAO * cornerAO;
    } else if (uLayerKind < 1.5) {
        // Floor: warm grounded tone slightly darker than sunlit N/S walls
        orientShade = 0.76;
    } else {
        // Ceiling: dimmer moody overhead tone
        orientShade = 0.58;
    }

    // Distance-based corridor dimming (classic OpenGL dim torchlight + dreamcore depth)
    float camDist = length(VAR_WORLD_POSITION - uCameraPos);
    float torchFalloff = 1.0 / (1.0 + 0.0022 * camDist + 0.0000080 * camDist * camDist);
    float farShadow = mix(1.0, 0.14, smoothstep(130.0, 720.0, camDist));
    float depthShade = clamp(torchFalloff * 0.70 + farShadow * 0.30, 0.06, 1.0);

    // Subtle warm golden spill around the rotating exit polyhedron
    float goalDist = length(VAR_WORLD_POSITION - uGoalPos);
    float goalGlow = 1.0 / (1.0 + 0.006 * goalDist + 0.00024 * goalDist * goalDist);

    vec3 shaded = linTex * orientShade * contactAO * depthShade * 0.70;
    BASE_COLOR = vec4(shaded, 1.0);
    EMISSIVE_COLOR = shaded * (0.14 + 0.20 * torchFalloff)
        + linTex * vec3(0.46, 0.31, 0.08) * goalGlow * contactAO * 0.36;
    ROUGHNESS = uRoughness;
    METALNESS = uMetalness;
    SPECULAR_AMOUNT = uSpecAmount;
}
