#version 440
// Fades a scrolling page out towards its top and bottom.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float tall;    // height of the page, in pixels
    float above;   // how far the fade reaches at the top, in pixels
    float below;
};
layout(binding = 1) uniform sampler2D source;

void main() {
    float y = qt_TexCoord0.y * tall;
    float top = above > 0.5 ? smoothstep(0.0, above, y) : 1.0;
    float bottom = below > 0.5 ? smoothstep(0.0, below, tall - y) : 1.0;
    fragColor = texture(source, qt_TexCoord0) * top * bottom * qt_Opacity;
}
