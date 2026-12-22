from videos import *
import csv,re
def main():
    rows=[]
    for path in sorted((ROOT/"videos").glob("*.mp4")):
        csvpath=path.with_name(path.stem+"_frames.csv");frames=list(csv.DictReader(csvpath.open(encoding="utf-8-sig")))
        unique={int(v["frame"]) for v in frames};panels={v["panel"] for v in frames}
        decode=subprocess.run([ffmpeg(),"-v","error","-progress","pipe:1","-i",str(path),"-an","-f","null","-"],capture_output=True,text=True)
        counts=re.findall(r"^frame=(\d+)",decode.stdout,re.M);n=int(counts[-1]) if counts else 0
        target=sorted(set(v["source"] for v in frames));exact=True
        for file in target:
            f=next((d/file for d in (ROOT/"data/baseline_500Hz",ROOT/"handoff/wrench_500Hz",ROOT/"handoff/matched_speed_500Hz") if (d/file).is_file()))
            with np.load(f) as z:
                go=[r for r in frames if r["source"]==file]
                for r in go:
                    i=int(r["physics_index"]);expect=min(round(float(r["frame_t"])/.002),len(z["qpos"])-1)
                    exact=exact and i==expect and abs(float(r["L_N"])-z["grf"][i,0])<.001 and abs(float(r["R_N"])-z["grf"][i,1])<.001
        rows.append(dict(file=path.name,decoded_frames=n,source_frames=len(unique),panels=len(panels),render_FPS=FPS,coincident=bool(exact),decoder_code=decode.returncode,pass_test=bool(n==len(unique) and exact and decode.returncode==0)))
    writecsv(ROOT/"evidence/video_frame_check.csv",rows)
    figs=sorted((ROOT/"figures").glob("[0-9][0-9]_*.png"))
    sheet=Image.new("RGB",(960,((len(figs)+2)//3)*159),"#f1f3f3")
    for k,path in enumerate(figs):
        with Image.open(path) as im:
            im.thumbnail((315,155));sheet.paste(im,((k%3)*320,(k//3)*159))
    sheet.save(TMP/"figure_review.jpg")
if __name__=="__main__":main()

