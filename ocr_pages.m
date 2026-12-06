#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <ImageIO/ImageIO.h>
#import <Vision/Vision.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>

static void usage(FILE *stream) {
    fputs("Usage: ocr_pages [--languages en-US,de-DE] [--] FILE ...\n", stream);
}

// ImageIO can decode partial scans. Check the chunk lengths before giving it the pixels.
static BOOL hasCompletePNGChunks(NSData *data) {
    const unsigned char *bytes = data.bytes;
    NSUInteger offset = 8; // Skip the signature, which ImageIO checks.
    while (offset <= data.length && data.length - offset >= 12) {
        uint32_t length;
        memcpy(&length, bytes + offset, sizeof(length));
        length = CFSwapInt32BigToHost(length);
        if (length > data.length - offset - 12) return NO;
        if (memcmp(bytes + offset + 4, "IEND", 4) == 0) return length == 0;
        offset += 12u + (NSUInteger)length;
    }
    return NO;
}

static CGImageRef copyPNG(NSURL *url, CGImagePropertyOrientation *orientation) {
    NSData *data = [NSData dataWithContentsOfURL:url options:NSDataReadingMappedIfSafe error:NULL];
    if (!hasCompletePNGChunks(data)) return NULL;
    CGImageSourceRef source = CGImageSourceCreateWithData((__bridge CFDataRef)data, NULL);
    if (!source) return NULL;
    CGImageRef image = NULL;
    CFStringRef type = CGImageSourceGetType(source);
    if (type && CFEqual(type, CFSTR("public.png")) && CGImageSourceGetCount(source)) {
        NSDictionary *properties = CFBridgingRelease(
            CGImageSourceCopyPropertiesAtIndex(source, 0, NULL));
        NSInteger value = [properties[(__bridge NSString *)kCGImagePropertyOrientation] integerValue];
        if (value >= 1 && value <= 8) *orientation = (CGImagePropertyOrientation)value;
        image = CGImageSourceCreateImageAtIndex(source, 0, NULL);
    }
    CFRelease(source);
    return image;
}

static CGImageRef copyCover(NSURL *url) {
    CGPDFDocumentRef document = CGPDFDocumentCreateWithURL((__bridge CFURLRef)url);
    if (!document) return NULL;
    CGPDFPageRef page = CGPDFDocumentIsUnlocked(document) ? CGPDFDocumentGetPage(document, 1) : NULL;
    CGImageRef image = NULL;
    if (page) {
        CGRect box = CGRectIntersection(CGPDFPageGetBoxRect(page, kCGPDFCropBox),
                                        CGPDFPageGetBoxRect(page, kCGPDFMediaBox));
        CGFloat w = CGRectGetWidth(box);
        CGFloat h = CGRectGetHeight(box);
        if (!CGRectIsEmpty(box) && isfinite(w) && isfinite(h)) {
            BOOL sideways = (CGPDFPageGetRotationAngle(page) % 180) != 0;
            CGRect display = CGRectMake(0, 0, sideways ? h : w, sideways ? w : h);
            CGPDFReal unit = 1;
            CGPDFDictionaryGetNumber(CGPDFPageGetDictionary(page), "UserUnit", &unit);
            if (!isfinite(unit) || unit <= 0) unit = 1;
            CGFloat scale = fmin(2.0 * unit, 4096.0 / fmax(w, h));
            size_t width = (size_t)ceil(display.size.width * scale);
            size_t height = (size_t)ceil(display.size.height * scale);
            CGColorSpaceRef rgb = CGColorSpaceCreateDeviceRGB();
            CGContextRef context = CGBitmapContextCreate(NULL, width, height, 8, 0, rgb,
                                                         kCGImageAlphaNoneSkipLast);
            CGColorSpaceRelease(rgb);
            if (context) {
                CGRect canvas = CGRectMake(0, 0, width, height);
                CGContextSetRGBFillColor(context, 1, 1, 1, 1);
                CGContextFillRect(context, canvas);
                // The PDF drawing transform can shrink a page but won't enlarge it.
                CGContextScaleCTM(context, scale, scale);
                CGContextConcatCTM(context, CGPDFPageGetDrawingTransform(
                    page, kCGPDFCropBox, display, 0, true));
                CGContextClipToRect(context, box);
                CGContextDrawPDFPage(context, page);
                image = CGBitmapContextCreateImage(context);
                CGContextRelease(context);
            }
        }
    }
    CGPDFDocumentRelease(document);
    return image;
}

static NSDictionary *recognize(NSString *path, NSArray<NSString *> *languages) {
    NSURL *url = [NSURL fileURLWithPath:path];
    NSString *name = url.lastPathComponent;
    if (![NSFileManager.defaultManager isReadableFileAtPath:path]) {
        fprintf(stderr, "%s: cannot read input\n", name.UTF8String);
        return nil;
    }
    struct stat info;
    if (stat(url.fileSystemRepresentation, &info) != 0 || !S_ISREG(info.st_mode)) {
        fprintf(stderr, "%s: expected a regular file\n", name.UTF8String);
        return nil;
    }
    NSString *extension = url.pathExtension.lowercaseString;
    CGImagePropertyOrientation orientation = kCGImagePropertyOrientationUp;
    CGImageRef image;
    if ([extension isEqualToString:@"png"]) {
        image = copyPNG(url, &orientation);
    } else if ([extension isEqualToString:@"pdf"]) {
        image = copyCover(url);
    } else {
        fprintf(stderr, "%s: expected a .png or .pdf file\n", name.UTF8String);
        return nil;
    }
    if (!image) {
        fprintf(stderr, "%s: cannot decode the first page\n", name.UTF8String);
        return nil;
    }
    BOOL sideways = orientation >= kCGImagePropertyOrientationLeftMirrored;
    size_t width = sideways ? CGImageGetHeight(image) : CGImageGetWidth(image);
    size_t height = sideways ? CGImageGetWidth(image) : CGImageGetHeight(image);
    VNImageRequestHandler *handler = [[VNImageRequestHandler alloc]
        initWithCGImage:image orientation:orientation options:@{}];
    CGImageRelease(image);
    VNRecognizeTextRequest *request = [[VNRecognizeTextRequest alloc] init];
    request.recognitionLevel = VNRequestTextRecognitionLevelAccurate;
    if (languages.count) request.recognitionLanguages = languages;
    NSError *error = nil;
    if (![handler performRequests:@[request] error:&error]) {
        if (error) {
            fprintf(stderr, "%s: Vision failed (%s %ld): %s\n", name.UTF8String,
                    error.domain.UTF8String, (long)error.code, error.localizedDescription.UTF8String);
        } else {
            fprintf(stderr, "%s: Vision returned failure without an NSError\n", name.UTF8String);
        }
        return nil;
    }

    NSMutableArray *lines = [NSMutableArray array];
    for (VNRecognizedTextObservation *observation in request.results) {
        VNRecognizedText *candidate = [observation topCandidates:1].firstObject;
        if (!candidate.string.length) continue;
        CGRect box = CGRectIntersection(observation.boundingBox, CGRectMake(0, 0, 1, 1));
        if (CGRectIsEmpty(box)) continue;
        [lines addObject:@{
            @"text": candidate.string,
            @"box": @[@(CGRectGetMinX(box)), @(1.0 - CGRectGetMaxY(box)),
                      @(CGRectGetWidth(box)), @(CGRectGetHeight(box))]
        }];
    }
    return @{@"source": name, @"page": @1, @"width": @(width), @"height": @(height),
             @"lines": lines};
}

int main(int argc, char **argv) {
    @autoreleasepool {
        NSMutableArray<NSString *> *arguments = [NSMutableArray array];
        for (int j = 1; j < argc; j++) {
            NSString *arg = [NSString stringWithUTF8String:argv[j]];
            if (!arg) {
                fputs("arguments must be UTF-8\n", stderr);
                return 2;
            }
            [arguments addObject:arg];
        }
        NSArray<NSString *> *languages = nil;
        NSUInteger i = 0;
        while (i < arguments.count && [arguments[i] hasPrefix:@"-"]) {
            NSString *option = arguments[i++];
            if ([option isEqualToString:@"--"]) break;
            if ([option isEqualToString:@"--help"] && arguments.count == 1) {
                usage(stdout);
                return 0;
            }
            if (![option isEqualToString:@"--languages"] || languages || i == arguments.count) {
                usage(stderr);
                return 2;
            }
            NSMutableArray<NSString *> *tags = [NSMutableArray array];
            for (NSString *part in [arguments[i++] componentsSeparatedByString:@","]) {
                NSString *tag = [part stringByTrimmingCharactersInSet:
                                      NSCharacterSet.whitespaceAndNewlineCharacterSet];
                if (!tag.length || [tag hasPrefix:@"-"]) {
                    usage(stderr);
                    return 2;
                }
                [tags addObject:tag];
            }
            languages = tags;
        }
        if (i == arguments.count) {
            usage(stderr);
            return 2;
        }

        NSMutableSet<NSString *> *names = [NSMutableSet set];
        for (NSUInteger j = i; j < arguments.count; j++) {
            if (!arguments[j].length) {
                usage(stderr);
                return 2;
            }
            NSString *name = arguments[j].lastPathComponent;
            if ([names containsObject:name]) {
                fprintf(stderr, "%s: duplicate input filename\n", name.UTF8String);
                return 2;
            }
            [names addObject:name];
        }
        NSMutableArray *pages = [NSMutableArray array];
        for (; i < arguments.count; i++) {
            @autoreleasepool {
                NSDictionary *page = recognize(arguments[i], languages);
                if (!page) return 1;
                [pages addObject:page];
            }
        }
        NSData *data = [NSJSONSerialization dataWithJSONObject:@{@"pages": pages}
                                                       options:NSJSONWritingPrettyPrinted error:nil];
        if (!data || fwrite(data.bytes, 1, data.length, stdout) != data.length ||
            fputc('\n', stdout) == EOF || fflush(stdout) == EOF) {
            fputs("cannot write JSON output\n", stderr);
            return 1;
        }
        return 0;
    }
}
