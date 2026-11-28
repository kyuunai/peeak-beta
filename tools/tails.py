import json, sys
import numpy as np
an = sys.argv[1]
db = np.load(an + r"\db.npy")
cut = json.load(open(an + r"\cutlist.json"))
end = {"A":"r","B":"s","C":"vowel","D":"m","E":"m","F":"m","G":"vowel","H":"m","I":"v","J":"d","L":"vowel","M":"n","N":"s","O":"ng","P":"d","Q":"vowel","R":"t","S":"z","T":"t","V":"p","W":"m","X":"d","Y1":"z","Y2":"m","Z":"vowel","AA":"m","BB":"vowel"}
for c in cut:
    a, b = c["src_in"], c["src_out"]
    i, j = int(a*100), int(b*100)
    seg = db[i:j]
    k = np.convolve(seg, np.ones(3)/3, "same")
    l36 = a + (np.where(k > -36)[0][-1] + 1) / 100
    l44 = a + (np.where(k > -44)[0][-1] + 1) / 100
    f36 = a + np.where(k > -36)[0][0] / 100
    print(f"{c['n']:3} {a:6.2f}-{b:6.2f} end={end[c['n']]:5} first>-36 {f36:6.2f} (lead {f36-a:.2f}) last>-36 {l36:6.2f} (tail {b-l36:.2f}) last>-44 {l44:6.2f} (tail {b-l44:.2f})")
