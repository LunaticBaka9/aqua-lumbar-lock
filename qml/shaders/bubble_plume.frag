VARYING vec4 vBubbleInfo;

void MAIN()
{
    float h = vBubbleInfo.x;
    float brightness = vBubbleInfo.y;
    float isMist = vBubbleInfo.z;
    float radialFrac = vBubbleInfo.w;

    vec4 sprite = texture(uBubbleMap, UV0);

    // Soft radial aerated mist puff for fine micro-bubbles forming the hazy jet core
    vec2 centered = UV0 * 2.0 - 1.0;
    float dist = length(centered);
    float mistAlpha = exp(-(dist * dist) * 3.6) * smoothstep(1.0, 0.20, dist);

    vec3 crispCol = mix(vec3(0.68, 0.92, 1.0), vec3(1.0, 1.0, 1.0), sprite.r);
    vec3 mistCol = vec3(0.62, 0.86, 0.98);

    // Blend glossy glass bubble with misty micro-droplet according to size tier
    vec3 col = mix(crispCol, mistCol, isMist * 0.72) * brightness;
    float baseAlpha = mix(sprite.a * 0.86, mistAlpha * 0.24 + sprite.a * 0.16, isMist);

    // Smooth emergence at bottom rock crevice + subtle top attenuation
    float envFade = smoothstep(0.0, 0.045, h) * (1.0 - smoothstep(0.90, 1.0, h) * 0.30);
    // Feather outer fringe bubbles slightly softer than core column
    float edgeSoft = mix(1.0, 0.78, radialFrac);
    float outAlpha = clamp(baseAlpha * envFade * edgeSoft, 0.0, 0.92);

    if (outAlpha < 0.012) {
        discard;
    }

    FRAGCOLOR = vec4(col, outAlpha);
}
