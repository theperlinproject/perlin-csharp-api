using System;
namespace Perlin;

/// <summary>SDK-local flags translated to actual event IDs by the C bridge.</summary>
[Flags]
public enum Events : uint { None=0, Tick=1, Frame=2, ChatReceived=4, Key=8, Command=16 }

/// <summary>One instance per loaded WebAssembly module. Only subscribe to events you use.</summary>
public abstract class PluginBase
{
    public virtual Events Subscriptions => Events.None;
    public virtual void OnEnable() { }
    public virtual void OnDisable() { }
    public virtual void OnTick(float deltaSeconds,ulong tick) { }
    public virtual void OnFrame(float deltaSeconds,float fps,int guiWidth,int guiHeight) { }
    public virtual void OnChatReceived(string sender,string message) { }
    public virtual void OnKey(string id,bool down) { }
    public virtual void OnCommand(string name,string args,ulong player) { }
}
