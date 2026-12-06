// Exercise the same decoders as the CLI without starting a Vision request.
#define main ocr_cli_entry
#import "../ocr_pages.m"
#undef main

static BOOL isFixtureSize(CGImageRef image) {
    return image && CGImageGetWidth(image) == 1200 && CGImageGetHeight(image) == 600;
}

static BOOL coverInkIsInPlace(CGImageRef cover) {
    CGColorSpaceRef gray = CGColorSpaceCreateDeviceGray();
    CGContextRef context = CGBitmapContextCreate(NULL, 1200, 600, 8, 1200, gray, kCGImageAlphaNone);
    CGColorSpaceRelease(gray);
    if (!context) return NO;
    CGContextDrawImage(context, CGRectMake(0, 0, 1200, 600), cover);
    const unsigned char *pixels = CGBitmapContextGetData(context);
    unsigned top = 0, bottom = 0, outside = 0;
    for (int y = 0; y < 600; y++) {
        for (int x = 0; x < 1200; x++) {
            if (pixels[y * 1200 + x] >= 128) continue;
            if (x >= 90 && x < 400 && y >= 100 && y < 165) top++;
            else if (x >= 90 && x < 400 && y >= 420 && y < 478) bottom++;
            else outside++;
        }
    }
    CGContextRelease(context);
    if (top >= 1500 && bottom >= 1500 && outside == 0) return YES;
    fprintf(stderr, "cover ink misplaced: top=%u bottom=%u outside=%u\n", top, bottom, outside);
    return NO;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 4) {
            fputs("Usage: raster columns.png cover.pdf scaled.pdf\n", stderr);
            return 2;
        }
        CGImagePropertyOrientation orientation = kCGImagePropertyOrientationUp;
        CGImageRef png = copyPNG([NSURL fileURLWithPath:@(argv[1])], &orientation);
        CGImageRef cover = copyCover([NSURL fileURLWithPath:@(argv[2])]);
        CGImageRef scaled = copyCover([NSURL fileURLWithPath:@(argv[3])]);
        BOOL sized = isFixtureSize(png) && orientation == kCGImagePropertyOrientationUp &&
                     isFixtureSize(cover);
        if (!sized) fputs("expected two 1200 x 600 images and an upright PNG\n", stderr);
        BOOL scaledSize = scaled && CGImageGetWidth(scaled) == 600 && CGImageGetHeight(scaled) == 300;
        if (!scaledSize) fputs("expected a 600 x 300 rotated crop with a custom unit\n", stderr);
        BOOL passed = sized && scaledSize && coverInkIsInPlace(cover);
        if (png) CGImageRelease(png);
        if (cover) CGImageRelease(cover);
        if (scaled) CGImageRelease(scaled);
        if (passed) puts("PASS: PNG dimensions and first-page PDF ink positions");
        return passed ? 0 : 1;
    }
}
