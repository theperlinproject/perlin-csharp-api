using System;
using System.Runtime.InteropServices;
using System.Text;

namespace Perlin;

/// <summary>Perlin's C SDK through explicit, length-delimited UTF-8 interop.</summary>
public static unsafe partial class Api
{
    private const string Native = "perlin_native";
    [LibraryImport(Native, EntryPoint = "pcs_log")] private static partial int LogNative(byte* p, uint len);
    [LibraryImport(Native, EntryPoint = "pcs_message")] private static partial int MessageNative(byte* p, uint len);
    [LibraryImport(Native, EntryPoint = "pcs_toast")] private static partial int ToastNative(byte* p, uint len, int ms);
    [LibraryImport(Native, EntryPoint = "pc_clock")] private static partial int ClockNative(long* value);
    [LibraryImport(Native, EntryPoint = "pc_player_position")] private static partial int PositionNative(double* x, double* y, double* z);
    [LibraryImport(Native, EntryPoint = "pcs_register_command")] private static partial int RegisterCommandNative(byte* a,uint an,byte* b,uint bn,byte* c,uint cn);
    [LibraryImport(Native, EntryPoint = "pcs_unregister_command")] private static partial int UnregisterCommandNative(byte* p,uint n);
    [LibraryImport(Native, EntryPoint = "pcs_register_key")] private static partial int RegisterKeyNative(byte* a,uint an,byte* b,uint bn,byte* c,uint cn);
    private static byte[] Utf8(string text) => Encoding.UTF8.GetBytes(text ?? throw new ArgumentNullException(nameof(text)));
    public static int Log(string text) { var b=Utf8(text); fixed(byte* p=b) return LogNative(p,(uint)b.Length); }
    public static int Message(string text) { var b=Utf8(text); fixed(byte* p=b) return MessageNative(p,(uint)b.Length); }
    public static int Toast(string text,int milliseconds) { var b=Utf8(text); fixed(byte* p=b) return ToastNative(p,(uint)b.Length,milliseconds); }
    public static int Clock(out long value) { long v=0; int rc=ClockNative(&v); value=v; return rc; }
    public static int PlayerPosition(out double x,out double y,out double z) {
        double a=0,b=0,c=0; int rc=PositionNative(&a,&b,&c); x=a;y=b;z=c;return rc;
    }
    public static int RegisterCommand(string name,string usage,string description) {
        var a=Utf8(name);var b=Utf8(usage);var c=Utf8(description);
        fixed(byte* ap=a,bp=b,cp=c) return RegisterCommandNative(ap,(uint)a.Length,bp,(uint)b.Length,cp,(uint)c.Length);
    }
    public static int UnregisterCommand(string name) {var b=Utf8(name);fixed(byte* p=b)return UnregisterCommandNative(p,(uint)b.Length);}
    public static int RegisterKey(string id,string label,string fallback) {
        var a=Utf8(id);var b=Utf8(label);var c=Utf8(fallback);
        fixed(byte* ap=a,bp=b,cp=c)return RegisterKeyNative(ap,(uint)a.Length,bp,(uint)b.Length,cp,(uint)c.Length);
    }
    public static bool TextEquals(string left,string right) => string.Equals(left,right,StringComparison.Ordinal);
}
public static class Status
{
    public const int Ok=0, UnknownOp=-1, Denied=-2, BadArguments=-3, Unavailable=-4, NotFound=-5, Failed=-6;
}
