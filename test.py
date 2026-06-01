import os
import tkinter as tk
from tkinter import filedialog, messagebox
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point
import laspy
import os
import numpy as np
import pandas as pd
from shapely.geometry import Point
import geopandas as gpd
import laspy
from shapely import points

def las_to_shp(las_path, shp_path, epsg=4546):
    """
    LAS点云转点Shapefile（高速版）
    """

    try:
        print("读取 LAS...")
        las = laspy.read(las_path)

        x = np.asarray(las.x)  # 已经是 numpy array（不要再 np.array()）
        y = np.asarray(las.y)
        z = np.asarray(las.z)

        if len(x) == 0:
            raise ValueError("LAS 文件没有点")

        print(f"点数：{len(x)}")

        # 🚀 核心优化：向量化构建几何
        print("构建几何（向量化）...")
        geometry = points(x, y)   # shp本身不支持真正3D分析，Z可作为属性

        # 🚀 直接构建 GeoDataFrame（避免多余 df）
        gdf = gpd.GeoDataFrame(
            {
                "X": x,
                "Y": y,
                "Z": z
            },
            geometry=geometry,
            crs=f"EPSG:{epsg}"
        )

        print("写入 SHP...")
        gdf.to_file(shp_path)

        print("LAS 转换完成！")
        return shp_path

    except Exception as e:
        print("LAS 转换失败：", e)
        raise

def shp_to_las(shp_path, elevation_field, out_las):
    gdf = gpd.read_file(shp_path)

    xs = []
    ys = []
    zs = []

    for _, row in gdf.iterrows():

        geom = row.geometry
        z = row[elevation_field]

        if geom.geom_type == "Point":

            xs.append(geom.x)
            ys.append(geom.y)
            zs.append(z)

        elif geom.geom_type == "LineString":

            coords = list(geom.coords)

            for x, y in coords:
                xs.append(x)
                ys.append(y)
                zs.append(z)

    xs = np.array(xs)
    ys = np.array(ys)
    zs = np.array(zs)

    header = laspy.LasHeader(point_format=3, version="1.2")

    las = laspy.LasData(header)

    las.x = xs
    las.y = ys
    las.z = zs

    las.write(out_las)

    print("LAS生成完成:", out_las)

def dat_to_las(dat_path, las_path):
    """
    DAT -> LAS
    DAT 文件每行格式: 序号, 编码, X, Y, Z
    """
    # 读取 CSV / TXT
    df = pd.read_csv(dat_path, header=None, names=['id', 'code', 'X', 'Y', 'Z'])

    # 提取坐标列
    x = df['X'].values
    y = df['Y'].values
    z = df['Z'].values

    if len(x) == 0:
        raise ValueError("DAT 文件没有坐标数据")

    # 创建 LAS 文件
    header = laspy.LasHeader(point_format=3, version="1.2")
    las = laspy.LasData(header)
    las.x = x
    las.y = y
    las.z = z

    las.write(las_path)
    print(f"DAT 转换完成: {las_path}")

def las_to_dat(las_path, out_dat, code="song", ):
    """
    las转dat
    :param las_path: 输入las路径
    :param out_dat: 输出dat路径
    :param code: 代号（统一填充）
    """

    las = laspy.read(las_path)

    xs = las.x
    ys = las.y
    zs = las.z

    with open(out_dat, "w", encoding="utf-8") as f:
        for i, (x, y, z) in enumerate(zip(xs, ys, zs), start=1):
            line = f"{i},{code},{x:.3f},{y:.3f},{z:.3f}\n"
            f.write(line)

    print("DAT生成完成:", out_dat)

def dat_to_shp(dat_path, shp_path, crs="EPSG:4546"):

    df = pd.read_csv(dat_path, sep=",", header=None, encoding="gbk")

    # 提取字段（直接用 numpy，避免复制）
    x = df[2].values
    y = df[3].values
    z = df[4].values
    code = df[1].astype(str).values

    # 🚀 向量化构建点（比循环快很多）
    geometry = points(x, y, z)

    gdf = gpd.GeoDataFrame(
        {"X": x, "Y": y, "Z": z, "code": code},
        geometry=geometry,
        crs=crs
    )

    gdf.to_file(shp_path, encoding="utf-8")

    print(f"转换完成：{shp_path}")


def shp_to_dat(shp_path, dat_path,
               elevation_field="Z",
               code_field="code"):
    """
    SHP → DAT
    输出格式：序号, code, X, Y, Z
    """

    # 1. 读取 shp
    gdf = gpd.read_file(shp_path)

    # 2. X Y
    xs = gdf.geometry.x
    ys = gdf.geometry.y

    # -------------------------------
    # 3. Z 处理（核心优化）
    # -------------------------------

    # 判断是否存在“有效Z”
    has_geometry_z = gdf.geometry.has_z.any()

    if has_geometry_z:
        zs = gdf.geometry.z
    else:
        if elevation_field in gdf.columns:
            zs = gdf[elevation_field]
        else:
            raise ValueError(f"没有Z字段：{elevation_field}")

    # 👉 关键增强：如果 Z 全为 0 或几乎为 0 → 强制用字段
    zs_array = np.array(zs, dtype=float)

    if np.all((zs_array == 0) | np.isnan(zs_array)):
        if elevation_field in gdf.columns:
            zs = gdf[elevation_field]
        else:
            raise ValueError("Z全为0且没有可替代字段")

    # -------------------------------
    # 4. code 字段处理（关键改进）
    # -------------------------------
    if code_field in gdf.columns:
        codes = gdf[code_field].astype(str).fillna("")
    else:
        codes = [""] * len(gdf)

    # -------------------------------
    # 5. 写 DAT
    # -------------------------------
    with open(dat_path, "w", encoding="gbk") as f:
        for i, (x, y, z, code) in enumerate(zip(xs, ys, zs, codes), start=1):
            # 再保险：防 NaN
            z = 0 if z is None or (isinstance(z, float) and np.isnan(z)) else z
            line = f"{i},{code},{x},{y},{z}\n"
            f.write(line)

    print(f"转换完成：{dat_path}")
class ConverterGUI:
    def __init__(self, root):
        self.root = root
        root.title("las/dat/shp互转工具")

        # 输入文件
        tk.Label(root, text="输入文件").grid(row=0, column=0, sticky='e')
        self.entry_input = tk.Entry(root, width=50)
        self.entry_input.grid(row=0, column=1)
        tk.Button(root, text="选择", command=self.choose_input).grid(row=0, column=2)

        # 输出文件
        tk.Label(root, text="输出文件").grid(row=1, column=0, sticky='e')
        self.entry_output = tk.Entry(root, width=50)
        self.entry_output.grid(row=1, column=1)
        tk.Button(root, text="选择", command=self.choose_output).grid(row=1, column=2)

        # 转换类型下拉
        tk.Label(root, text="转换类型").grid(row=2, column=0, sticky='e')
        self.var_mode = tk.StringVar()
        self.menu_mode = tk.OptionMenu(root, self.var_mode, "")
        self.menu_mode.grid(row=2, column=1, sticky='w')

        # EPSG输入
        tk.Label(root, text="SHP EPSG").grid(row=3, column=0, sticky='e')
        self.entry_epsg = tk.Entry(root)
        self.entry_epsg.insert(0, "4326")
        self.entry_epsg.grid(row=3, column=1, sticky='w')

        # 高程字段输入（用于SHP -> LAS DAT）
        tk.Label(root, text="高程字段名").grid(row=4, column=0, sticky='e')
        self.entry_elev_field = tk.Entry(root)
        self.entry_elev_field.insert(0, "Z")
        self.entry_elev_field.grid(row=4, column=1, sticky='w')

        # 执行按钮
        tk.Button(root, text="开始转换", command=self.run).grid(row=5, column=1)

    def choose_input(self):
        path = filedialog.askopenfilename(filetypes=[("点云/矢量文件", "*.las *.shp *.dat")])
        if path:
            self.entry_input.delete(0, tk.END)
            self.entry_input.insert(0, path)
            self.update_modes(path)

    def choose_output(self):
        path = filedialog.asksaveasfilename(defaultextension=".shp", filetypes=[("SHP文件", "*.shp"), ("LAS文件", "*.las"), ("DAT文件", "*.dat")])
        if path:
            self.entry_output.delete(0, tk.END)
            self.entry_output.insert(0, path)

    def update_modes(self, input_path):
        ext = os.path.splitext(input_path)[1].lower()
        self.menu_mode['menu'].delete(0, 'end')
        options = []
        if ext == ".las":
            options = ["LAS -> SHP", "LAS -> DAT"]
        elif ext == ".shp":
            options = ["SHP -> LAS", "SHP -> DAT"]
        elif ext == ".dat":
            options = ["DAT -> LAS", "DAT -> SHP"]
        for opt in options:
            # 为每个选项创建回调函数，设置模式并更新输出路径
            self.menu_mode['menu'].add_command(
                label=opt,
                command=lambda value=opt: self.set_mode_and_update_path(value, input_path)
            )
        if options:
            self.set_mode_and_update_path(options[0], input_path)

    def set_mode_and_update_path(self, mode, input_path):
        """设置转换模式并更新输出路径"""
        self.var_mode.set(mode)
        self.update_output_path(input_path, mode)

    def update_output_path(self, input_path, mode):
        """根据输入路径和转换模式生成默认输出路径"""
        if not input_path:
            return

        dir_name = os.path.dirname(input_path)
        base_name = os.path.splitext(os.path.basename(input_path))[0]

        # 根据转换模式确定输出扩展名
        if mode == "LAS -> SHP":
            ext = ".shp"
        elif mode == "LAS -> DAT":
            ext = ".dat"
        elif mode == "SHP -> LAS":
            ext = ".las"
        elif mode == "SHP -> DAT":
            ext = ".dat"
        elif mode == "DAT -> LAS":
            ext = ".las"
        elif mode == "DAT -> SHP":
            ext = ".shp"
        else:
            return

        output_path = os.path.join(dir_name, f"{base_name}_converted{ext}")
        self.entry_output.delete(0, tk.END)
        self.entry_output.insert(0, output_path)

    def run(self):
        input_file = self.entry_input.get()
        output_file = self.entry_output.get()
        epsg = int(self.entry_epsg.get())
        elev_field = self.entry_elev_field.get()
        mode = self.var_mode.get()

        if not os.path.exists(input_file):
            messagebox.showerror("错误", "输入文件不存在！")
            return
        if not output_file:
            messagebox.showerror("错误", "请指定输出文件！")
            return

        try:
            if mode == "LAS -> SHP":
                las_to_shp(input_file, output_file, epsg)
            elif mode == "LAS -> DAT":
                las_to_dat(input_file, output_file)
            elif mode == "SHP -> LAS":
                shp_to_las(input_file, elev_field, output_file)
            elif mode == "SHP -> DAT":
                shp_to_dat(input_file, output_file,elev_field)
            elif mode == "DAT -> LAS":
                dat_to_las(input_file, output_file)
            elif mode == "DAT -> SHP":
                dat_to_shp(input_file, output_file, epsg)
            else:
                messagebox.showerror("错误", "未知转换类型！")
                return
            messagebox.showinfo("完成", f"{mode} 转换完成！")
        except Exception as e:
            messagebox.showerror("错误", str(e))

# --------------------- 启动 ---------------------

if __name__ == "__main__":
    root = tk.Tk()
    app = ConverterGUI(root)
    root.mainloop()