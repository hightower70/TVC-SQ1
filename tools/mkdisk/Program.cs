// mkdisk OUT.dsk FILE...: a 720 KB FAT12 floppy image (YATE's format: 112 root entries, 1 KB
// clusters) with the files in its root, in the order given. Fails if one does not fit.
using YATE.Core.Emulation.Files;

if (args.Length < 2)
{
    Console.Error.WriteLine("usage: mkdisk OUT.dsk FILE...");
    return 2;
}

byte[] image = PortableFat12DiskFormat.Fat720K.CreateEmptyImage();
var fs = PortableFat12DiskFileSystem.Read(image);
foreach (string file in args.Skip(1))
{
    if (!fs.AddFile(image, file, File.ReadAllBytes(file), out string message))
    {
        Console.Error.WriteLine($"{Path.GetFileName(file)}: {message}");
        return 1;
    }
}

File.WriteAllBytes(args[0], image);
Console.WriteLine($"{args[0]}: {args.Length - 1} files");
return 0;
