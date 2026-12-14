package ly.alramsha.network;

import com.google.android.gms.tasks.Task;
import com.google.mlkit.vision.barcode.common.Barcode;
import com.google.mlkit.vision.codescanner.GmsBarcodeScanner;
import com.google.mlkit.vision.codescanner.GmsBarcodeScannerOptions;
import com.google.mlkit.vision.codescanner.GmsBarcodeScanning;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

@CapacitorPlugin(name = "PhoneCameraScanner")
public class PhoneCameraScannerPlugin extends Plugin {

    @PluginMethod
    public void scan(PluginCall call) {
        boolean qrOnly = Boolean.TRUE.equals(call.getBoolean("qrOnly", false));
        GmsBarcodeScannerOptions.Builder options = new GmsBarcodeScannerOptions.Builder();
        if (qrOnly) {
            options.setBarcodeFormats(Barcode.FORMAT_QR_CODE);
        } else {
            options.setBarcodeFormats(
                Barcode.FORMAT_QR_CODE,
                Barcode.FORMAT_CODE_128,
                Barcode.FORMAT_CODE_39,
                Barcode.FORMAT_EAN_13,
                Barcode.FORMAT_UPC_A
            );
        }
        options.enableAutoZoom();

        GmsBarcodeScanner scanner = GmsBarcodeScanning.getClient(getContext(), options.build());
        Task<Barcode> task = scanner.startScan();
        task.addOnSuccessListener(barcode -> {
            String value = barcode.getRawValue();
            if (value == null || value.trim().isEmpty()) {
                call.reject("empty_scan_result");
                return;
            }
            JSObject result = new JSObject();
            result.put("value", value.trim());
            result.put("format", barcode.getFormat());
            call.resolve(result);
        });
        task.addOnCanceledListener(() -> call.reject("scan_cancelled"));
        task.addOnFailureListener(error -> call.reject("camera_scan_failed", error));
    }
}
