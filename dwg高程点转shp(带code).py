import arcpy
import os
import tempfile
import shutil
import time

arcpy.env.overwriteOutput = True


def dwg_to_shp_with_code(dwg_path, out_shp, search_radius="2 Meters"):
    """
    单个DWG转SHP（稳定版）
    """

    temp_dir = tempfile.mkdtemp()
    temp_gdb = os.path.join(temp_dir, "temp.gdb")

    try:
        print(f"\n===== 处理: {os.path.basename(dwg_path)} =====")

        # ========================
        # 1. 创建临时GDB
        # ========================
        arcpy.CreateFileGDB_management(temp_dir, "temp.gdb")

        # ========================
        # 2. CAD → GDB
        # ========================
        arcpy.conversion.CADToGeodatabase(
            input_cad_datasets=dwg_path,
            out_gdb_path=temp_gdb,
            out_dataset_name="cad_data",
            reference_scale=1000
        )

        point_fc = os.path.join(temp_gdb, "cad_data", "Point")
        anno_fc = os.path.join(temp_gdb, "cad_data", "TextPoint")

        if not arcpy.Exists(point_fc):
            raise Exception("未找到Point图层")

        if not arcpy.Exists(anno_fc):
            raise Exception("未找到Annotation图层")

        # ========================
        # 3. 空间连接（限制距离）
        # ========================
        join_fc = os.path.join(temp_gdb, "point_join")

        arcpy.analysis.SpatialJoin(
            target_features=point_fc,
            join_features=anno_fc,
            out_feature_class=join_fc,
            join_operation="JOIN_ONE_TO_ONE",
            join_type="KEEP_ALL",
            match_option="CLOSEST",
            search_radius=search_radius
        )

        # ========================
        # 4. 自动识别字段
        # ========================
        fields = [f.name for f in arcpy.ListFields(join_fc)]

        z_field = next((f for f in fields if f.lower() in ["elevation", "z", "height"]), None)
        text_field = "Text"

        if not z_field:
            raise Exception("未找到高程字段")
        if not text_field:
            raise Exception("未找到文本字段")

        print(f"识别字段: Z={z_field}, TEXT={text_field}")

        # ========================
        # 5. 添加标准字段（关键！）
        # ========================
        arcpy.AddField_management(join_fc, "code", "TEXT", field_length=50)
        arcpy.AddField_management(join_fc, "Z_val", "DOUBLE")
        arcpy.AddField_management(join_fc, "X", "DOUBLE")
        arcpy.AddField_management(join_fc, "Y", "DOUBLE")

        with arcpy.da.UpdateCursor(
                join_fc,
                ["SHAPE@", text_field, z_field, "code", "Z_val", "X", "Y"]
        ) as cursor:
            for row in cursor:
                geom = row[0]
                p = geom.centroid

                row[3] = row[1]      # code
                row[4] = row[2]      # Z
                row[5] = p.X         # X
                row[6] = p.Y         # Y

                cursor.updateRow(row)

        # ========================
        # 6. 字段映射导出（只保留需要字段）
        # ========================
        field_mappings = arcpy.FieldMappings()

        def keep_field(fc, in_field, out_name):
            fm = arcpy.FieldMap()
            fm.addInputField(fc, in_field)

            f = fm.outputField
            f.name = out_name
            f.aliasName = out_name
            fm.outputField = f

            return fm

        field_mappings.addFieldMap(keep_field(join_fc, "code", "code"))
        field_mappings.addFieldMap(keep_field(join_fc, "Z_val", "Z"))
        field_mappings.addFieldMap(keep_field(join_fc, "X", "X"))
        field_mappings.addFieldMap(keep_field(join_fc, "Y", "Y"))

        arcpy.conversion.FeatureClassToFeatureClass(
            join_fc,
            os.path.dirname(out_shp),
            os.path.basename(out_shp),
            field_mapping=field_mappings
        )

        print(f"✅ 输出完成: {out_shp}")

    finally:
        # ========================
        # 7. 清理临时数据（强力版）
        # ========================
        try:
            del join_fc, point_fc, anno_fc
        except:
            pass

        arcpy.ClearWorkspaceCache_management()
        time.sleep(2)

        try:
            shutil.rmtree(temp_dir)
            print("🧹 临时GDB已删除")
        except Exception as e:
            print("⚠️ 删除失败（一般不影响结果）:", e)


# ========================
# ✅ 批量处理
# ========================
def batch_dwg_to_shp(input_folder, output_folder):
    """
    批量DWG处理
    """

    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    dwg_files = [f for f in os.listdir(input_folder) if f.lower().endswith(".dwg")]

    if not dwg_files:
        print("❌ 未找到DWG文件")
        return

    for dwg in dwg_files:
        dwg_path = os.path.join(input_folder, dwg)
        out_name = os.path.splitext(dwg)[0] + ".shp"
        out_shp = os.path.join(output_folder, out_name)

        try:
            if arcpy.Exists(out_shp):
                arcpy.Delete_management(out_shp)

            dwg_to_shp_with_code(dwg_path, out_shp)

        except Exception as e:
            print(f"❌ 失败: {dwg} -> {e}")


# ========================
# ✅ 主程序
# ========================

if __name__ == "__main__":
    dwg = r"G:\data\2026\04\和康补\test.dwg"
    out = r"G:\data\2026\04\和康补\tets\points.shp"

    dwg_to_shp_with_code(dwg, out)

    # ===== 批量（可选）=====
    # batch_dwg_to_shp(
    #     input_folder=r"E:\test\dwg_folder",
    #     output_folder=r"E:\test\shp_out"
    # )
# ========================
# 示例
# ========================