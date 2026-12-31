// Build using the Windows .NET Framework compiler. No elevated rights or service.
using System;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Linq;
using System.Diagnostics;
using System.Collections.Generic;
using System.Threading;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;

internal static class StartupUpdate {
    #if MANUAL
    internal static readonly string Root = Directory.GetParent(AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\')).FullName;
#else
    internal static readonly string Root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
#endif
    internal static readonly JavaScriptSerializer Json = new JavaScriptSerializer();
    const int MaxZip = 128 * 1024 * 1024;
    internal static string Join(string dir,string file) { return Path.Combine(dir,file); }
    internal static void Require(bool ok) { if(!ok) throw new InvalidDataException(); }
    internal static Version Parse(string s) {
        Require(s!=null && Regex.IsMatch(s,@"\A(0|[1-9]\d{0,5})(\.(0|[1-9]\d{0,5})){2}\z"));
        return Version.Parse(s);
    }
    internal static void Safe(string path) {
        for(string p=Path.GetFullPath(path); p!=null; p=Path.GetDirectoryName(p))
            Require((File.GetAttributes(p)&FileAttributes.ReparsePoint)==0);
    }
    internal static string Hash(string file) {
        using(var stream=File.OpenRead(file))
        using(var sha=SHA256.Create())
            return BitConverter.ToString(sha.ComputeHash(stream)).Replace("-","").ToLowerInvariant();
    }
    internal static void Status(string state) {
        try {
            var dir=Directory.CreateDirectory(Join(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),Product));
            Safe(dir.FullName);
            string dest=Join(dir.FullName,"startup-update.txt");
            if(File.Exists(dest)) Safe(dest);
            File.WriteAllText(dest,DateTimeOffset.Now.ToString("o")+" "+state+Environment.NewLine);
        } catch {}
    }
    public class Release { public string tag_name; public bool? draft,prerelease; public Asset[] assets; }
    public class Asset { public string name,state,browser_download_url,digest; public long size; }
    internal static Asset Choose(Release[] releases,Version current,out Version next) {
        next=current;
        Asset result=null;
        foreach(var r in releases) {
            if(r.draft!=false || !(r.prerelease==false || (Beta && r.prerelease==true)) ||
                r.tag_name==null || !r.tag_name.StartsWith("v")) continue;
            Version v;
            try {v=Parse(r.tag_name.Substring(1));} catch(InvalidDataException){continue;}
            if(v<=next) continue;
            string name=Filename(v);
            var found=r.assets.Where(a=>a.name==name).ToArray();
            if(found.Length==0) continue;
            Require(found.Length==1);
            Asset a1=found[0];
            Require(a1.state=="uploaded" && a1.size>0 && a1.size<=MaxZip &&
                Regex.IsMatch(a1.digest??"",@"\Asha256:[0-9a-f]{64}\z") &&
                a1.browser_download_url=="https://github.com/FURUYAN1234/"+Repo+"/releases/download/v"+v+"/"+name);
            next=v; result=a1;
        }
        return result;
    }
    static void Receive(string url,Stream output,long max,bool asset) {
        var timer=Stopwatch.StartNew();
        for(int n=0;n<4;n++) {
            var req=(HttpWebRequest)WebRequest.Create(url);
            req.UserAgent="FURU-Startup-Update/1";
            req.AllowAutoRedirect=false;
            req.Timeout=req.ReadWriteTimeout=asset?20000:8000;
            using(var res=(HttpWebResponse)req.GetResponse()) {
                if(asset && (int)res.StatusCode>=300 && (int)res.StatusCode<400) {
                    var u=new Uri(res.Headers["Location"],UriKind.Absolute);
                    Require(u.Scheme=="https" && u.IsDefaultPort && u.UserInfo=="" &&
                        (u.Host=="release-assets.githubusercontent.com" || u.Host=="objects.githubusercontent.com"));
                    url=u.AbsoluteUri; continue;
                }
                Require(res.StatusCode==HttpStatusCode.OK && res.ContentLength<=max);
                using(var input=res.GetResponseStream()) {
                    byte[] buf=new byte[65536];
                    int count;
                    while((count=input.Read(buf,0,buf.Length))>0) {
                        Require(output.Length+count<=max && timer.Elapsed.TotalSeconds<(asset?240:20));
                        output.Write(buf,0,count);
                    }
                }
                return;
            }
        }
        throw new InvalidDataException();
    }
    internal static Release[] Query() {
        ServicePointManager.SecurityProtocol=SecurityProtocolType.Tls12;
        using(var data=new MemoryStream()) {
            Receive("https://api.github.com/repos/FURUYAN1234/"+Repo+"/releases?per_page=10",data,2000000,false);
            return Json.Deserialize<Release[]>(Encoding.UTF8.GetString(data.ToArray()));
        }
    }
    internal static HashSet<string> Extract(string zip,string folder,string prefix) {
        var names=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        long total=0;
        using(var archive=ZipFile.OpenRead(zip)) {
            Require(archive.Entries.Count<=5000);
            foreach(var entry in archive.Entries) {
                Require(entry.FullName.StartsWith(prefix,StringComparison.Ordinal));
                string name=entry.FullName.Substring(prefix.Length);
                Require(name.Length<230 && names.Add(name) && ((entry.ExternalAttributes>>16)&0xf000)!=0xa000);
                foreach(string part in name.Split('/')) {
                    Require(part.Length>0 && part.TrimEnd(' ','.')==part && part.IndexOfAny(Path.GetInvalidFileNameChars())<0 &&
                        !Regex.IsMatch(part,@"^(CON|NUL|PRN|AUX|COM\d|LPT\d)(\.|$)",RegexOptions.IgnoreCase));
                }
                Require(entry.Length>=0 && entry.Length<=MaxZip && (total+=entry.Length)<=512L*1024*1024);
                var path=Join(folder,name);
                Directory.CreateDirectory(Path.GetDirectoryName(path));
                Safe(Path.GetDirectoryName(path));
                using(var input=entry.Open())
                using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write)) {
                    byte[] buf=new byte[65536];
                    int n;
                    while((n=input.Read(buf,0,buf.Length))>0) {
                        Require(output.Length+n<=entry.Length);
                        output.Write(buf,0,n);
                    }
                    Require(output.Length==entry.Length);
                }
            }
        }
        return names;
    }
    internal static void Update(Version current, Version approved=null) {
        if(approved==null && File.Exists(Join(Root,"disable-auto-update.txt"))) {Status("disabled");return;}
        using(var mutex=new Mutex(false,@"Local\FURU.Startup."+Product)) {
            try {if(!mutex.WaitOne(0))return;} catch(AbandonedMutexException){}
            try {
                Status("checking "+current);
                Version next;
                var releases=Query();
                Asset asset=Choose(releases,current,out next);
                Require(releases.Length>0);
                if(approved!=null) Require(next==approved);
                if(asset==null){Status("current "+current);return;}
                string stage=Join(StagingParent,"FuruUpdate-"+Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(stage);
                try {
                    Safe(stage);
                    string zip=Join(stage,"download.zip");
                    using(var output=new FileStream(zip,FileMode.CreateNew,FileAccess.Write))
                        Receive(asset.browser_download_url,output,asset.size,true);
                    Require(new FileInfo(zip).Length==asset.size && "sha256:"+Hash(zip)==asset.digest);
                    string files=Join(stage,"files");
                    var names=Extract(zip,files,Prefix);
                    Verify(files,names,next);
                    Status("verified "+next);
                    Apply(files,current,next,approved!=null);
                    Status("installed "+next);
                } finally {
                    // This randomly created directory contains only our archive and regular files.
                    if(Directory.Exists(stage)){Safe(stage); Directory.Delete(stage,true);}
                }
            } finally {mutex.ReleaseMutex();}
        }
    }

    const string Product="CLIPDrop", Repo="clip-drop", Prefix="CLIP Drop/";
    static readonly bool Beta=false;
    static string StagingParent {get{return Root;}}
    static string Filename(Version v){return "CLIP-Drop-v"+v+"-win-x64.zip";}
    static string Pointer {get{return Join(Root,"active-version.txt");}}
    static string Payload(Version v){return Join(Root,"app-"+v);}
    internal static void Verify(string dir,HashSet<string> names,Version version) {
        // New archives wrap the payload with a launcher. Older beta archives are flat.
        var inner="app-"+version+"/";
        if(names.Contains("active-version.txt")) {
            Require(File.ReadAllText(Join(dir,"active-version.txt")).Trim()==version.ToString() &&
                names.Contains("CLIP Drop.exe") && names.All(n=>n.StartsWith(inner,StringComparison.Ordinal) ||
                n=="active-version.txt" || n=="CLIP Drop.exe" || n=="README-Update.txt"));
            dir=Join(dir,inner);
            names=new HashSet<string>(names.Where(n=>n.StartsWith(inner,StringComparison.Ordinal)).Select(n=>n.Substring(inner.Length)),StringComparer.OrdinalIgnoreCase);
        }
        var seen=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        foreach(string line in File.ReadLines(Join(dir,"SHA256SUMS.txt"))) {
            Require(line.Length>66 && line.Substring(64,2)=="  ");
            var name=line.Substring(66);
            Require(names.Contains(name) && seen.Add(name) && Hash(Join(dir,name))==line.Substring(0,64));
        }
        Require(seen.Contains("CLIP Drop.exe") && seen.Contains("CLIP-Drop-manual.pdf") &&
            seen.Contains("samples/mixed.clip") && seen.Add("SHA256SUMS.txt") && seen.SetEquals(names));
    }
    static Version Active(){
        Safe(Pointer);
        return Parse(File.ReadAllText(Pointer).Trim());
    }
    internal static void Apply(string files,Version current,Version next,bool manual=false) {
        Require(next>current && Active()==current);
        string target=Payload(next);
        Require(!Directory.Exists(target));
        string temp=Join(Root,Guid.NewGuid().ToString("N")+".tmp");
        if(File.Exists(Join(files,"active-version.txt"))) files=Join(files,"app-"+next);
        Require(manual || !File.Exists(Join(Root,"disable-auto-update.txt")));
        Directory.Move(files,target);
        try {
            File.WriteAllText(temp,next.ToString());
            File.Replace(temp,Pointer,Pointer+".previous");
        } catch {
            Directory.Move(target,files);
            throw;
        } finally {if(File.Exists(temp)) File.Delete(temp);}
    }
    static string Quote(string value) {
        return "\""+Regex.Replace(value,@"(\\*)(""|$)",m=>m.Groups[1].Value+m.Groups[1].Value+
            (m.Groups[2].Length>0?"\\\"":""))+"\"";
    }
    [STAThread]
    static int Main(string[] args) {
        try {
            var current=Active();
#if MANUAL
            Require(args.Length==2);
            Console.WriteLine("active "+current);
            if(Parse(args[1])!=current) return 0;
            if(args[0]=="check"){
                Version next;
                var releases=Query();
                Require(releases.Length>0);
                Choose(releases,current,out next);
                Console.WriteLine("latest "+next);
            } else {
                var approved=Parse(args[0]);
                Require(approved>current);
                Update(current,approved);
                Require(Active()==approved);
                Console.WriteLine("installed "+approved);
            }
            return 0;
#else
            var exe=Join(Payload(current),"CLIP Drop.exe");
            Safe(exe);
            Process.Start(new ProcessStartInfo(exe,String.Join(" ",args.Select(Quote))) {
                UseShellExecute=false,WorkingDirectory=Environment.CurrentDirectory
            }).Dispose();
            try { Update(current); } catch(Exception e) {Status("skipped "+e.GetType().Name);}
            return 0;
#endif
        } catch(Exception e) {
#if MANUAL
            Status("manual-check "+e.GetType().Name);
#else
            Status("launch-error "+e.GetType().Name);
            System.Windows.Forms.MessageBox.Show("CLIP Drop の起動に失敗しました。アプリのフォルダー全体を再展開してください。","CLIP Drop");
#endif
            return 1;
        }
    }
}
