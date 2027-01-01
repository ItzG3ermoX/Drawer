package my.germox.drawer;

import com.google.zxing.BinaryBitmap;
import com.google.zxing.DecodeHintType;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.ReaderException;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;
import java.util.EnumMap;
import java.util.Map;

/** Finds a QR code in one camera frame. */
final class Codes {
    private Codes() {}

    static String read(byte[] yuv, int width, int height) {
        Map<DecodeHintType, Object> hints = new EnumMap<DecodeHintType, Object>(DecodeHintType.class);
        hints.put(DecodeHintType.TRY_HARDER, Boolean.TRUE);
        try {
            return new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(
                new PlanarYUVLuminanceSource(yuv, width, height, 0, 0, width, height, false))), hints).getText();
        } catch (ReaderException e) {
            return null;
        } catch (RuntimeException e) {
            return null;                                   // a torn frame
        }
    }
}
