using Perlin;

namespace Hello;

public sealed class Plugin : PluginBase
{
    private int ticks;

    public override Events Subscriptions => Events.Tick | Events.Command | Events.Key | Events.ChatReceived;

    public override void OnEnable()
    {
        ticks = 0;
        Api.Log("Hello from C#!");
        Api.RegisterCommand("csharphello", "/csharphello", "Say hello from C#");
        Api.RegisterKey("hello", "C# greeting", "H");
    }

    public override void OnDisable()
    {
        Api.UnregisterCommand("csharphello");
        Api.Log("C# plugin disabled");
    }

    public override void OnTick(float deltaSeconds, ulong tick)
    {
        ticks++;
        if (ticks == 20)
        {
            ticks = 0;
            long now = 0L;
            if (Api.Clock(out now) == Status.Ok)
            {
                if (now > 0L)
                {
                    Api.Log("C# clock is working");
                }
            }
        }
    }

    public override void OnCommand(string name, string args, ulong player)
    {
        if (name == "csharphello")
        {
            Greet();
        }
    }

    public override void OnKey(string id, bool down)
    {
        if (down && id == "hello")
        {
            Greet();
        }
    }

    public override void OnChatReceived(string sender, string message)
    {
        if (message == "hello c#")
        {
            Api.Log(sender);
        }
    }

    private void Greet()
    {
        Api.Message("Hello from C# — powered by Perlin!");
        double x = 0.0;
        double y = 0.0;
        double z = 0.0;
        if (Api.PlayerPosition(out x, out y, out z) == Status.Ok)
        {
            if (y > 100.0)
            {
                Api.Toast("You're high up!", 1500);
            }
        }
    }
}
