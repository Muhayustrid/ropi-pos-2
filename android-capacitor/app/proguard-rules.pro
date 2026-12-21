# App-specific R8 rules for ROPI POS 2 (id.ropi.pos2).
# Keep Capacitor plugin classes, XML-inflated views, foreground service, and iMin SDK classes.
-keep class id.ropi.pos2.** extends com.getcapacitor.Plugin { *; }
-keep class id.ropi.pos2.OriginWebView { *; }
-keep class id.ropi.pos2.KeepAliveService { *; }
-keep class com.imin.** { *; }
-dontwarn com.imin.**
