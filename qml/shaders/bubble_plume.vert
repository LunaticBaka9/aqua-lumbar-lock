VARYING vec4 vBubbleInfo;

void MAIN()
{
    // INSTANCE_DATA: x=phase [0..1), y=rise speed, z=radius, w=azimuthal angle
    // INSTANCE_COLOR: r=radialFrac [0..1], g=wobbleFreq [0..1], b=brightness, a=isMist
    float plumeH = max(uPlumeHeight, 1.0);
    float h = fract(INSTANCE_DATA.x + (uTime * INSTANCE_DATA.y) / plumeH);
    float y = h * plumeH;

    // Inverted-cone dispersion: tight jet at rock crevice nozzle, gently widening upward
    float coneRadius = mix(uBaseRadius, uTopRadius, pow(h, 0.80));
    float radial = INSTANCE_COLOR.r * coneRadius;
    float angle = INSTANCE_DATA.w + h * 1.15;

    // Gentle horizontal sinusoidal micro-sway (slightly livelier on larger buoyant bubbles)
    float wFreq = 2.1 + INSTANCE_COLOR.g * 3.6;
    float wAmp = (0.28 + 0.95 * h) * (0.48 + 0.52 * (1.0 - INSTANCE_COLOR.a));
    float wobX = sin(uTime * wFreq + INSTANCE_DATA.w * 3.1 + h * 7.2) * wAmp;
    float wobZ = cos(uTime * (wFreq * 0.84) + INSTANCE_DATA.w * 2.3 + h * 5.8) * wAmp * 0.65;

    vec3 center = vec3(
        cos(angle) * radial + wobX,
        y,
        sin(angle) * radial * 0.65 + wobZ
    );

    // True camera-facing Billboard basis extracted from VIEW_MATRIX (world/model space)
    vec3 camRight = vec3(VIEW_MATRIX[0][0], VIEW_MATRIX[1][0], VIEW_MATRIX[2][0]);
    vec3 camUp = vec3(VIEW_MATRIX[0][1], VIEW_MATRIX[1][1], VIEW_MATRIX[2][1]);

    // Natural slight bubble expansion as hydrostatic pressure drops near the water surface
    float radius = INSTANCE_DATA.z * uSizeScale * (0.84 + 0.28 * h);
    VERTEX = center + (camRight * VERTEX.x + camUp * VERTEX.y) * radius;

    vBubbleInfo = vec4(h, INSTANCE_COLOR.b, INSTANCE_COLOR.a, INSTANCE_COLOR.r);
}
