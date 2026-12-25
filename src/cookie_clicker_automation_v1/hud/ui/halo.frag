#version 440
// Light spilling out around the glass, and none under it.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 size;     // of the glass, in pixels
    float reach;   // room around it, in pixels
    float corner;
    vec4 colour;   // strength in alpha
};

void main() {
    vec2 p = qt_TexCoord0 * (size + 2.0 * reach) - reach;
    vec2 q = abs(p - size * 0.5) - size * 0.5 + corner;
    float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - corner;
    float light = (0.55 * exp(-d / 5.0) + 0.45 * exp(-d / 16.0)) * smoothstep(0.0, reach * 0.35, reach - d);
    float a = colour.a * light * smoothstep(-0.6, 0.6, d);
    fragColor = vec4(colour.rgb * a, a) * qt_Opacity;
}
