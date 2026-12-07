VARYING vec3 vLocalPos;
VARYING vec2 vUv;

void VMAIN()
{
    vLocalPos = VERTEX;
    vUv = UV0;

    // Fish nose is at +Z, tail extends toward -Z.
    // Keep head steady and smoothly increase sinusoidal wave amplitude toward the tail.
    float spineNorm = clamp((0.35 - VERTEX.z / max(uBodyHalfLen, 1.0)) / 1.35, 0.0, 1.0);
    float weight = spineNorm * spineNorm;

    float wavePhase = uTime * uTailSpeed + VERTEX.z * 0.14 + uPhase;
    float sway = sin(wavePhase) * uTailAmp * weight;

    VERTEX.x += sway;

    // Approximate lateral normal tilt for realistic shimmering specular highlights
    float dSwayDz = cos(wavePhase) * 0.14 * uTailAmp * weight;
    NORMAL = normalize(vec3(NORMAL.x, NORMAL.y, NORMAL.z - dSwayDz * 0.55));
}
