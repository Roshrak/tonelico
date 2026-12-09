{ ... }:
{
  homeManager.media =
    { lib, pkgs, ... }:
    let
      imageMimeTypes = [
        "image/apng"
        "image/avif"
        "image/bmp"
        "image/gif"
        "image/heic"
        "image/jp2"
        "image/jpeg"
        "image/jxl"
        "image/png"
        "image/qoi"
        "image/svg+xml"
        "image/svg+xml-compressed"
        "image/tiff"
        "image/vnd.microsoft.icon"
        "image/webp"
        "image/x-dds"
        "image/x-exr"
        "image/x-portable-anymap"
        "image/x-portable-bitmap"
        "image/x-portable-graymap"
        "image/x-portable-pixmap"
        "image/x-qoi"
        "image/x-tga"
        "image/x-win-bitmap"
        "image/x-xbitmap"
        "image/x-xpixmap"
      ];

      videoMimeTypes = [
        "video/3gp"
        "video/3gpp"
        "video/3gpp2"
        "video/avi"
        "video/divx"
        "video/dv"
        "video/fli"
        "video/flv"
        "video/mkv"
        "video/mp2t"
        "video/mp4"
        "video/mp4v-es"
        "video/mpeg"
        "video/msvideo"
        "video/ogg"
        "video/quicktime"
        "video/vnd.apple.mpegurl"
        "video/vnd.avi"
        "video/vnd.divx"
        "video/vnd.mpegurl"
        "video/vnd.rn-realvideo"
        "video/webm"
        "video/x-avi"
        "video/x-flc"
        "video/x-flic"
        "video/x-flv"
        "video/x-m4v"
        "video/x-matroska"
        "video/x-mpeg2"
        "video/x-mpeg3"
        "video/x-ms-afs"
        "video/x-ms-asf"
        "video/x-ms-wmv"
        "video/x-ms-wmx"
        "video/x-ms-wvxvideo"
        "video/x-msvideo"
        "video/x-ogm"
        "video/x-ogm+ogg"
        "video/x-theora"
        "video/x-theora+ogg"
      ];

      audioMimeTypes = [
        "audio/aac"
        "audio/flac"
        "audio/mp4"
        "audio/mpeg"
        "audio/ogg"
        "audio/opus"
        "audio/wav"
        "audio/webm"
        "audio/x-aac"
        "audio/x-aiff"
        "audio/x-ape"
        "audio/x-flac"
        "audio/x-m4a"
        "audio/x-m4b"
        "audio/x-mp1"
        "audio/x-mp2"
        "audio/x-mp3"
        "audio/x-mpeg"
        "audio/x-mpegurl"
        "audio/x-mpg"
        "audio/x-opus+ogg"
        "audio/x-pn-aiff"
        "audio/x-pn-au"
        "audio/x-pn-wav"
        "audio/x-speex"
        "audio/x-vorbis"
        "audio/x-vorbis+ogg"
        "audio/x-wav"
        "audio/x-wavpack"
      ];

      pdfMimeTypes = [
        "application/pdf"
        "application/x-bzpdf"
        "application/x-ext-pdf"
        "application/x-gzpdf"
        "application/x-xzpdf"
      ];
    in
    {
      home.packages = with pkgs; [
        loupe
        swayimg
        amberol
        spotify-spotx
        papers
        vlc
        pavucontrol
        swappy
        easyeffects
        obs-studio
      ];

      programs.mpv = {
        enable = true;
        scripts = with pkgs.mpvScripts; [
          uosc
          thumbfast
        ];
        config = {
          hwdec = "auto-safe,vaapi";
          gpu-context = "wayland";
          save-position-on-quit = true;
          osc = false;
        };
      };

      xdg.mimeApps = {
        enable = true;
        defaultApplications =
          (lib.genAttrs imageMimeTypes (_: "org.gnome.Loupe.desktop"))
          // (lib.genAttrs videoMimeTypes (_: "mpv.desktop"))
          // (lib.genAttrs audioMimeTypes (_: "io.bassi.Amberol.desktop"))
          // (lib.genAttrs pdfMimeTypes (_: "org.gnome.Papers.desktop"));
      };

      # Keep ~/.config/mimeapps.list unmanaged so theme-profile-activate can
      # switch inode/directory between Luciole and Dolphin and existing
      # Plasma/browser associations are not overwritten. Defaults above are
      # still written to ~/.local/share/applications/mimeapps.list.
      xdg.configFile."mimeapps.list".enable = false;
    }
  ;
}
