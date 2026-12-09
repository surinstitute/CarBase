from catalog.models import (
    BaseModel,
    BatteryPack,
    Collection,
    CollectionVehicle,
    CommercialModel,
    EMotor,
    Engine,
    FuelTank,
    Group,
    Make,
    ModelGeneration,
    ModelGenerationSafetyReport,
    Platform,
    PowerTrain,
    PowerTrainArchitecture,
    Recall,
    Transmission,
    Vehicle,
)
from rest_framework import serializers

ARCHITECTURE_MAP = {
    PowerTrainArchitecture.ICE: "ice",
    PowerTrainArchitecture.MILD_HYBRID: "mild_hybrid",
    PowerTrainArchitecture.SERIES_HYBRID: "series_hybrid",
    PowerTrainArchitecture.PARALLEL_HYBRID: "parallel_hybrid",
    PowerTrainArchitecture.POWER_SPLIT_HYBRID: "power_split_hybrid",
    PowerTrainArchitecture.PHEV: "plug_in_hybrid",
    PowerTrainArchitecture.BEV: "battery_electric",
    PowerTrainArchitecture.FCEV: "fuel_cell_electric",
}

ENGINE_FUEL_TYPE_MAP = {
    "gasoline": "gasoline",
    "diesel": "diesel",
    "e85": "flex_fuel",
    "cng": "cng",
    "lpg": "lpg",
    "hydrogen": "hydrogen",
}

FUEL_SOURCE_MAP = {
    "gasoline": "gasoline",
    "diesel": "diesel",
    "e85": "ethanol",
    "cng": "cng",
    "lpg": "lpg",
    "hydrogen": "hydrogen",
}

PROPULSION_ROLES = {"traction", "mixed"}


def mark_first_primary(items):
    if not items:
        return items
    if any(item.get("isPrimary") for item in items):
        return items
    items[0]["isPrimary"] = True
    return items


class GroupSerializer(serializers.ModelSerializer):
    makeCount = serializers.IntegerField(source="make_count", read_only=True)
    modelYearCount = serializers.IntegerField(source="model_year_count", read_only=True)
    vehicleCount = serializers.IntegerField(source="vehicle_count", read_only=True)

    class Meta:
        model = Group
        fields = "__all__"


class MakeSerializer(serializers.ModelSerializer):
    modelGenerationCount = serializers.IntegerField(
        source="model_generation_count", read_only=True
    )
    modelYearCount = serializers.IntegerField(source="model_year_count", read_only=True)
    vehicleCount = serializers.IntegerField(source="vehicle_count", read_only=True)

    class Meta:
        model = Make
        fields = "__all__"


class BaseModelSerializer(serializers.ModelSerializer):
    modelGenerationId = serializers.UUIDField(
        source="model_generation_id", read_only=True
    )
    model = serializers.CharField(
        source="model_generation.commercial_model.name", read_only=True
    )
    make = serializers.UUIDField(
        source="model_generation.commercial_model.make.makeId", read_only=True
    )
    generation = serializers.SerializerMethodField()
    platform = serializers.UUIDField(
        source="model_generation.platform_id", read_only=True, allow_null=True
    )
    makeName = serializers.CharField(
        source="model_generation.commercial_model.make.name", read_only=True
    )
    makeSlug = serializers.CharField(
        source="model_generation.commercial_model.make.slug", read_only=True
    )
    platformName = serializers.CharField(
        source="model_generation.platform.name", read_only=True, allow_null=True
    )
    image = serializers.SerializerMethodField()
    architectures = serializers.SerializerMethodField()

    class Meta:
        model = BaseModel
        fields = (
            "id",
            "modelGenerationId",
            "model",
            "make",
            "makeName",
            "makeSlug",
            "platform",
            "platformName",
            "generation",
            "body_style",
            "year",
            "created_at",
            "updated_at",
            "image",
            "architectures",
        )

    def get_image(self, obj):
        placements = getattr(obj, "visible_image_placements", None)
        if placements is None:
            placements = obj.image_placements.filter(is_visible=True).select_related(
                "image"
            )

        placement = placements[0] if placements else None
        if placement is None:
            return None

        url = placement.image.file.url
        request = self.context.get("request")
        if request is not None:
            url = request.build_absolute_uri(url)

        return {
            "url": url,
            "alt": placement.alt_text or placement.image.title,
        }

    def get_generation(self, obj):
        return obj.model_generation.generation

    def get_architectures(self, obj):
        vehicles = getattr(obj, "catalog_vehicles", None)
        if vehicles is None:
            vehicles = obj.model_vehicles.all()

        return sorted(
            {
                ARCHITECTURE_MAP.get(
                    vehicle.powertrain.architecture, vehicle.powertrain.architecture
                )
                for vehicle in vehicles
                if vehicle.powertrain_id
            }
        )


class BaseModelDetailSerializer(BaseModelSerializer):
    safetyRatings = serializers.SerializerMethodField()
    variants = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()
    warranty = serializers.SerializerMethodField()

    class Meta(BaseModelSerializer.Meta):
        fields = BaseModelSerializer.Meta.fields + (
            "safetyRatings",
            "variants",
            "images",
            "warranty",
        )

    def get_safetyRatings(self, obj):
        return ModelGenerationSafetyReportSerializer(
            obj.model_generation.safety_reports.all(), many=True
        ).data

    def get_variants(self, obj):
        return VehicleSummarySerializer(
            obj.model_vehicles.all(), many=True, context=self.context
        ).data

    def get_images(self, obj):
        placements = getattr(obj, "visible_image_placements", None)
        if placements is None:
            placements = obj.image_placements.filter(is_visible=True).select_related(
                "image"
            )

        request = self.context.get("request")
        images = []
        for placement in placements:
            url = placement.image.file.url
            if request is not None:
                url = request.build_absolute_uri(url)
            images.append(
                {
                    "view": placement.view,
                    "url": url,
                    "alt": placement.alt_text or placement.image.title,
                }
            )
        return images

    def get_warranty(self, obj):
        warranty = getattr(obj, "warranty", None)
        if warranty is None:
            return None

        coverages = {}
        for name in ("basic", "drivetrain", "corrosion"):
            years = getattr(warranty, f"{name}_years")
            kilometers = getattr(warranty, f"{name}_kilometers")
            kilometers_unlimited = getattr(warranty, f"{name}_kilometers_unlimited")
            if years is not None or kilometers is not None or kilometers_unlimited:
                coverages[name] = {
                    "years": years,
                    "kilometers": kilometers,
                    "kilometersUnlimited": kilometers_unlimited,
                }
        return coverages or None


class PlatformSerializer(serializers.ModelSerializer):
    class Meta:
        model = Platform
        fields = "__all__"


class ModelGenerationSafetyReportSerializer(serializers.ModelSerializer):
    assessmentYear = serializers.IntegerField(source="assessment_year")
    overallStars = serializers.IntegerField(source="overall_stars")
    adultOccupantProtection = serializers.IntegerField(
        source="adult_occupant_protection"
    )
    childOccupantProtection = serializers.IntegerField(
        source="child_occupant_protection"
    )
    vulnerableRoadUserProtection = serializers.IntegerField(
        source="vulnerable_road_user_protection"
    )
    safetyAssist = serializers.IntegerField(source="safety_assist")
    sourceUrl = serializers.SerializerMethodField()

    class Meta:
        model = ModelGenerationSafetyReport
        fields = (
            "program",
            "assessmentYear",
            "overallStars",
            "adultOccupantProtection",
            "childOccupantProtection",
            "vulnerableRoadUserProtection",
            "safetyAssist",
            "sourceUrl",
        )

    def get_sourceUrl(self, obj):
        return obj.source_url or None


class ModelGenerationSerializer(serializers.ModelSerializer):
    generation = serializers.SerializerMethodField()
    model = serializers.CharField(source="commercial_model.name", read_only=True)
    make = serializers.UUIDField(source="commercial_model.make_id", read_only=True)
    makeName = serializers.CharField(
        source="commercial_model.make.name", read_only=True
    )
    platformName = serializers.CharField(
        source="platform.name", read_only=True, allow_null=True
    )
    startYear = serializers.IntegerField(
        source="start_year", read_only=True, allow_null=True
    )
    endYear = serializers.IntegerField(
        source="end_year", read_only=True, allow_null=True
    )

    class Meta:
        model = ModelGeneration
        fields = (
            "id",
            "model",
            "make",
            "makeName",
            "generation",
            "generation_prefix",
            "generation_number",
            "platform",
            "platformName",
            "startYear",
            "endYear",
        )

    def get_generation(self, obj):
        return obj.generation


class ModelGenerationDetailSerializer(ModelGenerationSerializer):
    models = BaseModelSerializer(source="model_years", many=True, read_only=True)

    class Meta(ModelGenerationSerializer.Meta):
        fields = ModelGenerationSerializer.Meta.fields + ("models",)


class CommercialModelSerializer(serializers.ModelSerializer):
    makeName = serializers.CharField(source="make.name", read_only=True)
    makeSlug = serializers.CharField(source="make.slug", read_only=True)
    generationCount = serializers.IntegerField(
        source="generation_count", read_only=True
    )
    startYear = serializers.IntegerField(
        source="start_year", read_only=True, allow_null=True
    )
    endYear = serializers.IntegerField(
        source="end_year", read_only=True, allow_null=True
    )

    class Meta:
        model = CommercialModel
        fields = (
            "id",
            "name",
            "make",
            "makeName",
            "makeSlug",
            "generationCount",
            "startYear",
            "endYear",
        )


class CommercialModelDetailSerializer(CommercialModelSerializer):
    generations = ModelGenerationSerializer(many=True, read_only=True)

    class Meta(CommercialModelSerializer.Meta):
        fields = CommercialModelSerializer.Meta.fields + ("generations",)


class EngineSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="engineId", read_only=True)
    fuelType = serializers.SerializerMethodField()
    displacementCc = serializers.IntegerField(source="displacement_cc", read_only=True)
    powerKw = serializers.FloatField(source="power_kW", read_only=True)
    cylinderCount = serializers.IntegerField(source="cylinder_count", read_only=True)

    class Meta:
        model = Engine
        fields = (
            "id",
            "fuelType",
            "displacementCc",
            "powerKw",
            "cylinderCount",
            "aspiration",
            "layout",
        )

    def get_fuelType(self, obj):
        return ENGINE_FUEL_TYPE_MAP.get(obj.energy_source, "other")


class BatteryPackSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="batteryPackId", read_only=True)
    grossCapacityKWh = serializers.SerializerMethodField()
    usableCapacityKWh = serializers.FloatField(
        source="usable_capacity_kWh", read_only=True
    )
    systemVoltage = serializers.SerializerMethodField()

    class Meta:
        model = BatteryPack
        fields = (
            "id",
            "chemistry",
            "grossCapacityKWh",
            "usableCapacityKWh",
            "systemVoltage",
        )

    def get_grossCapacityKWh(self, obj):
        if obj.gross_capacity_kWh is not None:
            return obj.gross_capacity_kWh
        return obj.capacity_kWh

    def get_systemVoltage(self, obj):
        if obj.voltage_V is None:
            return None
        return int(round(obj.voltage_V))


class FuelTankSerializer(serializers.ModelSerializer):
    class Meta:
        model = FuelTank
        fields = "__all__"


class EMotorSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="eMotorId", read_only=True)
    motorType = serializers.CharField(source="motor_type", read_only=True)
    powerKw = serializers.FloatField(source="power_kW", read_only=True)
    coolingType = serializers.CharField(source="cooling_type", read_only=True)

    class Meta:
        model = EMotor
        fields = (
            "id",
            "motorType",
            "powerKw",
            "coolingType",
        )


class PowerTrainSerializer(serializers.ModelSerializer):
    class Meta:
        model = PowerTrain
        fields = "__all__"


class TransmissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Transmission
        fields = "__all__"


class RecallSerializer(serializers.ModelSerializer):
    makerId = serializers.UUIDField(source="maker.makeId", read_only=True)
    makerName = serializers.CharField(source="maker.name", read_only=True)
    makerWebsite = serializers.URLField(source="maker.website", read_only=True)
    makerPhone = serializers.CharField(source="maker.phone", read_only=True)
    makerLegalRepresentative = serializers.CharField(
        source="maker.legal_representative", read_only=True
    )
    makerLogo = serializers.SerializerMethodField()
    recallNumber = serializers.CharField(source="recall_number", read_only=True)
    publishedDate = serializers.DateField(source="published_date", read_only=True)
    riskConsequence = serializers.CharField(source="risk_consequence", read_only=True)
    totalUnitsAffected = serializers.IntegerField(
        source="total_units_affected", read_only=True
    )
    sourceUrl = serializers.URLField(source="source_url", read_only=True)
    damageReport = serializers.CharField(source="damage_report", read_only=True)
    affectedModels = serializers.SerializerMethodField()

    class Meta:
        model = Recall
        fields = (
            "id",
            "makerId",
            "makerName",
            "makerWebsite",
            "makerPhone",
            "makerLegalRepresentative",
            "makerLogo",
            "recallNumber",
            "description",
            "risk",
            "riskConsequence",
            "countermeasure",
            "actions",
            "status",
            "publishedDate",
            "totalUnitsAffected",
            "sourceUrl",
            "damageReport",
            "affectedModels",
        )

    def get_makerLogo(self, obj):
        if not obj.maker.icon_svg:
            return None

        url = obj.maker.icon_svg.url
        request = self.context.get("request")
        if request is not None:
            url = request.build_absolute_uri(url)

        return url

    def get_affectedModels(self, obj):
        return [
            {
                "id": str(model.id),
                "name": model.model_generation.commercial_model.name,
                "year": model.year,
            }
            for model in obj.affected_models.all()
        ]


class VehicleSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="pk", read_only=True)
    variantName = serializers.CharField(
        source="variant_name", read_only=True, allow_null=True
    )
    assemblyCountry = serializers.CharField(
        source="assembly_country", read_only=True, allow_null=True
    )
    priceAmount = serializers.SerializerMethodField()
    priceCurrency = serializers.SerializerMethodField()
    lineage = serializers.SerializerMethodField()
    configuration = serializers.SerializerMethodField()
    monthlySales = serializers.SerializerMethodField()
    recalls = serializers.SerializerMethodField()

    class Meta:
        model = Vehicle
        fields = (
            "id",
            "variantName",
            "assemblyCountry",
            "priceAmount",
            "priceCurrency",
            "lineage",
            "configuration",
            "monthlySales",
            "recalls",
        )

    def get_monthlySales(self, obj):
        return [
            {"month": sale.month, "year": sale.year, "unitsSold": sale.units_sold}
            for sale in obj.monthly_sales.all()
        ]

    def get_priceAmount(self, obj):
        price = obj.price_amount
        return price.amount if price is not None else None

    def get_priceCurrency(self, obj):
        price = obj.price_amount
        return price.currency.code if price is not None else ""

    def get_recalls(self, obj):
        return [
            {
                "recallNumber": recall.recall_number,
                "description": recall.description,
                "risk": recall.risk,
                "riskConsequence": recall.risk_consequence,
                "countermeasure": recall.countermeasure,
                "actions": recall.actions,
                "status": recall.status,
                "publishedDate": (
                    recall.published_date.isoformat() if recall.published_date else None
                ),
                "sourceUrl": recall.source_url,
            }
            for recall in obj.model.recalls.all()
        ]

    def get_lineage(self, obj):
        lineage = {
            "makeId": str(obj.model.model_generation.commercial_model.make.makeId),
            "modelId": str(obj.model.id),
            "modelGenerationId": str(obj.model.model_generation_id),
            "makeName": obj.model.model_generation.commercial_model.make.name,
            "makeSlug": obj.model.model_generation.commercial_model.make.slug,
            "modelName": obj.model.model_generation.commercial_model.name,
            "modelYear": obj.model.year,
            "baseBodyStyle": obj.model.body_style,
        }
        model_generation = obj.model.model_generation
        if model_generation.platform_id:
            lineage["platformId"] = str(model_generation.platform.platformId)
            lineage["platformName"] = model_generation.platform.name
        if model_generation.generation:
            lineage["generationId"] = model_generation.generation
        return lineage

    def get_configuration(self, obj):
        configuration = {
            "powertrain": self._serialize_powertrain(obj.powertrain),
            "bodyStyle": obj.model.body_style,
        }
        if obj.transmissionId_id:
            configuration["transmissionId"] = str(obj.transmissionId.transmissionId)
        return configuration

    def to_representation(self, instance):
        data = super().to_representation(instance)
        images = self._serialize_images(instance)
        if images:
            data["images"] = images
        specs = self._serialize_specs(instance)
        if specs:
            data["specs"] = specs
        safety = self._serialize_safety(instance)
        if safety:
            data["safety"] = safety
        climate = self._serialize_climate(instance)
        if climate:
            data["climate"] = climate
        charging = self._serialize_charging(instance)
        if charging:
            data.setdefault("configuration", {})["charging"] = charging
        performance = self._serialize_performance(instance)
        if performance:
            data["performance"] = performance
        compliance = self._serialize_compliance(instance)
        if compliance:
            data["compliance"] = compliance
        return data

    def _serialize_images(self, obj):
        images = {}
        request = self.context.get("request")
        placements = getattr(obj.model, "visible_image_placements", None)
        if placements is None:
            placements = obj.model.image_placements.filter(
                is_visible=True
            ).select_related("image")

        for placement in placements:
            url = placement.image.file.url
            if request is not None:
                url = request.build_absolute_uri(url)
            key = {
                "left_side": "leftSide",
                "right_side": "rightSide",
                "front": "front",
                "rear": "rear",
                "silhouette": "silhouette",
            }[placement.view]
            images[key] = {
                "url": url,
                "alt": placement.alt_text or placement.image.title,
            }
        return images

    def _serialize_powertrain(self, powertrain):
        if powertrain is None:
            return None

        serialized = {
            "architecture": ARCHITECTURE_MAP.get(
                powertrain.architecture, powertrain.architecture
            ),
        }

        energy_sources = self._build_energy_sources(powertrain)
        if energy_sources:
            serialized["energySources"] = energy_sources

        energy_storage = self._build_energy_storage(powertrain)
        if energy_storage:
            serialized["energyStorage"] = energy_storage

        energy_converters = self._build_energy_converters(powertrain)
        if energy_converters:
            serialized["energyConverters"] = energy_converters

        traction_motors = self._build_traction_motors(powertrain)
        if traction_motors:
            serialized["tractionMotors"] = traction_motors

        return serialized

    def _build_energy_sources(self, powertrain):
        items = []

        for fitment in powertrain.fuel_fitments.all():
            items.append(
                {
                    "source": FUEL_SOURCE_MAP.get(
                        fitment.fuel_tank.fuel_type, fitment.fuel_tank.fuel_type
                    ),
                    "isPrimary": fitment.is_primary,
                }
            )

        for fitment in powertrain.battery_fitments.all():
            items.append(
                {
                    "source": "grid_electricity",
                    "isPrimary": fitment.is_primary,
                }
            )

        if not items:
            for fitment in powertrain.engine_fitments.all():
                items.append(
                    {
                        "source": FUEL_SOURCE_MAP.get(
                            fitment.engine.energy_source, fitment.engine.energy_source
                        ),
                        "isPrimary": fitment.is_primary,
                    }
                )

        return mark_first_primary(items)

    def _build_energy_storage(self, powertrain):
        items = [
            {
                "type": "battery_pack",
                "batteryPackId": str(fitment.battery_pack.batteryPackId),
                "capacityKwh": fitment.battery_pack.capacity_kWh,
                "isPrimary": fitment.is_primary,
            }
            for fitment in powertrain.battery_fitments.all()
        ]

        items.extend(
            {
                "type": "fuel_tank",
                "fuelTankId": str(fitment.fuel_tank.fuelTankId),
                "fuelCapacity": fitment.fuel_tank.capacity_L,
                "isPrimary": fitment.is_primary,
            }
            for fitment in powertrain.fuel_fitments.all()
        )

        return mark_first_primary(items)

    def _build_energy_converters(self, powertrain):
        items = [
            {
                "type": "combustion_engine",
                "engineId": str(fitment.engine.engineId),
                "engineName": fitment.engine.name,
                "fuelType": ENGINE_FUEL_TYPE_MAP.get(
                    fitment.engine.energy_source, "other"
                ),
                "displacementCc": fitment.engine.displacement_cc,
                "powerKw": fitment.engine.power_kW,
                "cylinderCount": fitment.engine.cylinder_count,
                "aspiration": fitment.engine.aspiration,
                "layout": fitment.engine.layout,
                "role": fitment.role,
                "isPrimary": fitment.is_primary,
            }
            for fitment in powertrain.engine_fitments.all()
        ]

        return mark_first_primary(items)

    def _build_traction_motors(self, powertrain):
        items = [
            {
                "electricMotorId": str(fitment.e_motor.eMotorId),
                "motorName": fitment.e_motor.name,
                "motorType": fitment.e_motor.motor_type,
                "powerKw": fitment.e_motor.power_kW,
                "torqueNm": fitment.e_motor.torque_Nm,
                "coolingType": fitment.e_motor.cooling_type,
                "role": fitment.role,
                "position": fitment.position,
                "quantity": fitment.quantity,
                "isPrimary": fitment.is_primary,
            }
            for fitment in powertrain.motor_fitments.all()
        ]

        return mark_first_primary(items)

    def _serialize_specs(self, obj):
        specs = {}

        length = self._measurement(obj.length_mm, "mm")
        if length:
            specs["length"] = length

        width = self._measurement(obj.width_mm, "mm")
        if width:
            specs["width"] = width

        height = self._measurement(obj.height_mm, "mm")
        if height:
            specs["height"] = height

        wheelbase = self._measurement(obj.wheelbase_mm, "mm")
        if wheelbase:
            specs["wheelbase"] = wheelbase

        curb_weight = self._measurement(obj.curb_weight_kg, "kg")
        if curb_weight:
            specs["curbWeight"] = curb_weight

        trunk_capacity = self._measurement(obj.trunk_capacity_liters, "L")
        if trunk_capacity:
            specs["trunkCapacity"] = trunk_capacity

        cargo_floor_width = self._measurement(
            obj.cargo_floor_width_between_wheel_houses_mm, "mm"
        )
        if cargo_floor_width:
            specs["cargoFloorWidthBetweenWheelHouses"] = cargo_floor_width

        front_cargo_capacity = self._measurement(obj.front_cargo_capacity_liters, "L")
        if front_cargo_capacity:
            specs["frontCargoCapacity"] = front_cargo_capacity

        max_cargo_capacity = self._measurement(
            obj.max_cargo_capacity_seats_folded_liters, "L"
        )
        if max_cargo_capacity:
            specs["maxCargoCapacitySeatsFolded"] = max_cargo_capacity

        if obj.door_count is not None:
            specs["doorCount"] = obj.door_count

        if obj.passenger_capacity is not None:
            specs["passengerCapacity"] = obj.passenger_capacity

        for api_field, model_field in (
            ("frontBrakes", "front_brakes"),
            ("rearBrakes", "rear_brakes"),
            ("frontSuspension", "front_suspension"),
            ("rearSuspension", "rear_suspension"),
        ):
            value = getattr(obj, model_field)
            if value:
                specs[api_field] = value

        front_tire = self._tire_size(obj, "front")
        if front_tire:
            specs["frontTire"] = front_tire

        rear_tire = self._tire_size(obj, "rear")
        if rear_tire:
            specs["rearTire"] = rear_tire

        return specs

    def _tire_size(self, obj, axle):
        width = getattr(obj, f"{axle}_tire_width_mm")
        aspect_ratio = getattr(obj, f"{axle}_tire_aspect_ratio")
        rim_diameter = getattr(obj, f"{axle}_rim_diameter_inches")
        if width is None:
            return None
        return {
            "widthMm": width,
            "aspectRatio": aspect_ratio,
            "rimDiameterInches": rim_diameter,
        }

    def _measurement(self, value, unit):
        if value is None:
            return None
        return {"value": value, "unit": unit}

    def _serialize_safety(self, obj):
        safety_assignment = getattr(obj, "safety_package_assignment", None)
        if safety_assignment is None:
            return None
        safety_package = safety_assignment.safety_package

        safety = {}

        collision_warnings = self._build_safety_section(
            safety_package,
            {
                "fcw": "collisionWarnings_fcw",
                "ldw": "collisionWarnings_ldw",
                "bsw": "collisionWarnings_bsw",
                "rctw": "collisionWarnings_rctw",
            },
        )
        if collision_warnings:
            safety["collisionWarnings"] = collision_warnings

        collision_intervention = self._build_safety_section(
            safety_package,
            {
                "aebCity": "collisionIntervention_aebCity",
                "aebPedestrian": "collisionIntervention_aebPedestrian",
                "aebHighway": "collisionIntervention_aebHighway",
                "aebRear": "collisionIntervention_aebRear",
            },
        )
        if collision_intervention:
            safety["collisionIntervention"] = collision_intervention

        driving_control_assistance = self._build_safety_section(
            safety_package,
            {
                "lka": "drivingControlAssistance_lka",
                "lca": "drivingControlAssistance_lca",
                "acc": "drivingControlAssistance_acc",
                "activeDrivingAssistanceDirectDriverMonitoring": "drivingControlAssistance_activeDrivingAssistanceDirectDriverMonitoring",
            },
        )
        if driving_control_assistance:
            safety["drivingControlAssistance"] = driving_control_assistance

        rear_seat_safety = self._build_safety_section(
            safety_package,
            {
                "childSafety": "rearSeatSafety_childSafety",
                "rearOccupantAlertEndOfTripReminder": "rearSeatSafety_rearOccupantAlertEndOfTripReminder",
            },
        )
        if rear_seat_safety:
            safety["rearSeatSafety"] = rear_seat_safety

        visibility_and_control = self._build_safety_section(
            safety_package,
            {
                "drl": "visibilityAndControl_drl",
                "rearViewCamera": "visibilityAndControl_rearViewCamera",
                "esc": "visibilityAndControl_esc",
                "tractionControl": "visibilityAndControl_tractionControl",
                "abs": "visibilityAndControl_abs",
            },
        )
        if visibility_and_control:
            safety["visibilityAndControl"] = visibility_and_control

        restraints = self._build_safety_section(
            safety_package,
            {
                "airbagSideFront": "restraints_airbagSideFront",
                "airbagSideRear": "restraints_airbagSideRear",
                "headProtectionAirbag": "restraints_headProtectionAirbag",
                "beltPretensioner": "restraints_beltPretensioner",
                "beltLoadLimiter": "restraints_beltLoadLimiter",
                "kneeAirbag": "restraints_kneeAirbag",
            },
        )
        if restraints:
            safety["restraints"] = restraints

        return safety

    def _serialize_climate(self, obj):
        climate_assignment = getattr(obj, "climate_package_assignment", None)
        if climate_assignment is None:
            return None
        climate_package = climate_assignment.climate_package

        climate = {"name": climate_package.name}
        for output_key, model_field in (
            ("zoneCount", "zone_count"),
            ("automaticClimateControl", "automatic_climate_control"),
            ("rearClimateControl", "rear_climate_control"),
            ("cabinAirFilter", "cabin_air_filter"),
            ("airPurificationSystem", "air_purification_system"),
            ("remotePreconditioning", "remote_preconditioning"),
            ("heatPump", "heat_pump"),
            ("heatedFrontSeats", "heated_front_seats"),
            ("heatedRearSeats", "heated_rear_seats"),
            ("heatedSteeringWheel", "heated_steering_wheel"),
        ):
            value = getattr(climate_package, model_field)
            if value is not None:
                climate[output_key] = value

        for output_key, model_field, unit in (
            ("coolingCapacity", "cooling_capacity_kw", "kW"),
            ("coolingPowerDraw", "cooling_power_draw_kw", "kW"),
            ("refrigerantCharge", "refrigerant_charge_g", "g"),
            ("refrigerantGwp", "refrigerant_gwp", "CO2e/kg"),
            ("coolingCop", "cooling_cop", "kW thermal/kW electric"),
        ):
            value = getattr(climate_package, model_field)
            if value is not None:
                climate[output_key] = self._measurement(value, unit)

        for output_key, model_field in (
            ("refrigerantType", "refrigerant_type"),
            ("compressorType", "compressor_type"),
        ):
            value = getattr(climate_package, model_field)
            if value is not None:
                climate[output_key] = value
        return climate

    def _build_safety_section(self, safety_package, field_map):
        section = {}
        for output_key, model_field in field_map.items():
            value = getattr(safety_package, model_field)
            if value is not None:
                section[output_key] = value
        return section

    def _serialize_charging(self, obj):
        charging = {}
        charging_assignment = getattr(obj, "charging_package_assignment", None)
        charging_package = (
            charging_assignment.charging_package
            if charging_assignment is not None
            else None
        )

        if charging_package is not None:
            ac_charging = self._serialize_charging_capability(
                charging_package.ac_max_power_kw,
                charging_package.ac_max_voltage_v,
                charging_package.ac_max_current_a,
                charging_package.ac_phases,
            )
            if ac_charging:
                charging["acCharging"] = ac_charging

            dc_charging = self._serialize_charging_capability(
                charging_package.dc_max_power_kw,
                charging_package.dc_max_voltage_v,
                charging_package.dc_max_current_a,
                None,
            )
            if dc_charging:
                charging["dcCharging"] = dc_charging

            bidirectional = self._build_safety_section(
                charging_package,
                {
                    "v2l": "v2l",
                    "v2h": "v2h",
                    "v2g": "v2g",
                },
            )
            if bidirectional:
                charging["bidirectionalCharging"] = bidirectional

        ports = [
            self._serialize_charging_port(port) for port in obj.charging_ports.all()
        ]
        if ports:
            charging["ports"] = ports

        charge_times = [
            self._serialize_charge_time_result(result)
            for result in obj.charge_time_results.all()
        ]
        if charge_times:
            charging["chargeTimes"] = charge_times

        return charging

    def _serialize_charging_capability(
        self, max_power_kw, max_voltage_v, max_current_a, phases
    ):
        if max_power_kw is None:
            return None
        capability = {"maxPowerKw": max_power_kw}
        if max_voltage_v is not None:
            capability["maxVoltageV"] = max_voltage_v
        if max_current_a is not None:
            capability["maxCurrentA"] = max_current_a
        if phases is not None:
            capability["phases"] = phases
        return capability

    def _serialize_charging_port(self, port):
        data = {
            "currentType": port.current_type,
            "connector": port.connector,
        }
        if port.location:
            data["location"] = port.location
        return data

    def _serialize_charge_time_result(self, result):
        data = {
            "currentType": result.current_type,
            "sourceStateOfChargePercent": result.source_state_of_charge_percent,
            "targetStateOfChargePercent": result.target_state_of_charge_percent,
            "durationMinutes": result.duration_minutes,
        }
        if result.connector:
            data["connector"] = result.connector
        if result.supply_context:
            data["supplyContext"] = result.supply_context
        if result.power_kw is not None:
            data["powerKw"] = result.power_kw
        if result.is_primary:
            data["isPrimary"] = result.is_primary
        if result.note:
            data["note"] = result.note
        return data

    def _serialize_performance(self, obj):
        performance = {}

        efficiency = [
            self._serialize_result_with_cycle_scope(item)
            for item in obj.efficiency_results.all()
        ]
        if efficiency:
            performance["efficiency"] = efficiency

        range_results = [
            self._serialize_result_with_cycle_scope(item)
            for item in obj.range_results.all()
        ]
        if range_results:
            performance["range"] = range_results

        emissions = [
            self._serialize_result_with_cycle_scope(item, "criteria")
            for item in obj.emissions_results.all()
        ]
        if emissions:
            performance["emissions"] = emissions

        acceleration = [
            self._serialize_metric_result(item)
            for item in obj.acceleration_results.all()
        ]
        if acceleration:
            performance["acceleration"] = acceleration

        top_speed = [
            self._serialize_top_speed_result(item)
            for item in obj.top_speed_results.all()
        ]
        if top_speed:
            performance["topSpeed"] = top_speed

        power = self._build_computed_power_results(obj)
        if power:
            performance["power"] = power

        torque = self._build_computed_torque_results(obj)
        if torque:
            performance["torque"] = torque

        return performance

    def _build_computed_power_results(self, obj):
        powertrain = obj.powertrain
        if not powertrain:
            return []

        items = []
        engine_fitments = self._propulsion_engine_fitments(powertrain)
        motor_fitments = self._propulsion_motor_fitments(powertrain)

        combustion_power_kw = sum(
            fitment.engine.power_kW
            for fitment in engine_fitments
            if fitment.engine.power_kW is not None
        )
        if combustion_power_kw > 0:
            items.append(
                {
                    "metric": "combustion_engine_power",
                    "value": combustion_power_kw,
                    "unit": "kw",
                    "isPrimary": not motor_fitments,
                }
            )

        electric_power_kw = sum(
            fitment.e_motor.power_kW * (fitment.quantity or 1)
            for fitment in motor_fitments
            if fitment.e_motor.power_kW is not None
        )
        if electric_power_kw > 0:
            items.append(
                {
                    "metric": "electric_motor_power",
                    "value": electric_power_kw,
                    "unit": "kw",
                    "isPrimary": not engine_fitments,
                }
            )

        return [item for item in items if item["value"] is not None]

    def _build_computed_torque_results(self, obj):
        powertrain = obj.powertrain
        if not powertrain:
            return []

        engine_fitments = self._propulsion_engine_fitments(powertrain)
        motor_fitments = self._propulsion_motor_fitments(powertrain)
        if engine_fitments or len(motor_fitments) != 1:
            return []

        fitment = motor_fitments[0]
        torque_nm = fitment.e_motor.torque_Nm
        if torque_nm is None:
            return []

        return [
            {
                "metric": "peak_torque",
                "value": torque_nm * (fitment.quantity or 1),
                "unit": "nm",
                "isPrimary": True,
            }
        ]

    def _propulsion_engine_fitments(self, powertrain):
        return [
            fitment
            for fitment in powertrain.engine_fitments.all()
            if fitment.role in PROPULSION_ROLES
        ]

    def _propulsion_motor_fitments(self, powertrain):
        return [
            fitment
            for fitment in powertrain.motor_fitments.all()
            if fitment.role in PROPULSION_ROLES
        ]

    def _serialize_result_with_cycle_scope(self, item, metric_field="metric"):
        data = {
            "metric": getattr(item, metric_field),
            "value": item.value,
            "unit": item.unit,
        }
        if item.cycle:
            data["cycle"] = item.cycle
        if item.scope:
            data["scope"] = item.scope
        if item.is_primary:
            data["isPrimary"] = item.is_primary
        return data

    def _serialize_metric_result(self, item):
        data = {
            "metric": item.metric,
            "value": item.value,
            "unit": item.unit,
        }
        if item.is_primary:
            data["isPrimary"] = item.is_primary
        return data

    def _serialize_top_speed_result(self, item):
        data = {
            "value": item.value,
            "unit": item.unit,
        }
        if item.is_primary:
            data["isPrimary"] = item.is_primary
        return data

    def _serialize_compliance(self, obj):
        compliance = {}

        approvals = [
            self._serialize_regulatory_approval(item)
            for item in obj.regulatory_approvals.all()
        ]
        if approvals:
            compliance["approvals"] = approvals

        emissions = [
            self._serialize_compliance_record(item)
            for item in obj.compliance_records.all()
            if item.category == "emissions"
        ]
        if emissions:
            compliance["emissions"] = emissions

        safety = [
            self._serialize_compliance_record(item)
            for item in obj.compliance_records.all()
            if item.category == "safety"
        ]
        if safety:
            compliance["safety"] = safety

        return compliance

    def _serialize_compliance_record(self, item):
        data = {"standard": item.standard}
        if item.region:
            data["region"] = item.region
        if item.classification:
            data["classification"] = item.classification
        if item.is_primary:
            data["isPrimary"] = item.is_primary
        return data

    def _serialize_regulatory_approval(self, item):
        data = {
            "authority": item.authority,
            "jurisdiction": item.jurisdiction,
            "scheme": item.scheme,
            "domain": item.domain,
            "standard": item.standard,
            "status": item.status,
        }
        if item.classification:
            data["classification"] = item.classification
        if item.identifier:
            data["identifier"] = item.identifier
        if item.valid_from:
            data["validFrom"] = item.valid_from.isoformat()
        if item.valid_to:
            data["validTo"] = item.valid_to.isoformat()
        if item.is_primary:
            data["isPrimary"] = item.is_primary
        if item.references:
            data["references"] = item.references
        source_docs = [
            self._serialize_approval_source_doc(doc) for doc in item.source_docs.all()
        ]
        if source_docs:
            data["sourceDocs"] = source_docs
        if item.notes:
            data["notes"] = item.notes
        return data

    def _serialize_approval_source_doc(self, doc):
        data = {"url": doc.url}
        if doc.title:
            data["title"] = doc.title
        if doc.publisher:
            data["publisher"] = doc.publisher
        if doc.document_type:
            data["documentType"] = doc.document_type
        if doc.published_at:
            data["publishedAt"] = doc.published_at.isoformat()
        if doc.language:
            data["language"] = doc.language
        if doc.is_primary:
            data["isPrimary"] = doc.is_primary
        if doc.notes:
            data["notes"] = doc.notes
        return data


class VehicleSummarySerializer(VehicleSerializer):
    class Meta:
        model = Vehicle
        fields = (
            "id",
            "variantName",
            "priceAmount",
            "priceCurrency",
            "lineage",
            "configuration",
        )

    def get_configuration(self, obj):
        configuration = {"bodyStyle": obj.model.body_style}
        powertrain = obj.powertrain
        if powertrain is not None:
            serialized_powertrain = {
                "architecture": ARCHITECTURE_MAP.get(
                    powertrain.architecture, powertrain.architecture
                ),
            }
            energy_storage = self._build_energy_storage(powertrain)
            if energy_storage:
                serialized_powertrain["energyStorage"] = energy_storage

            power_outputs = [
                {
                    "type": "combustion_engine",
                    "powerKw": fitment.engine.power_kW,
                }
                for fitment in powertrain.engine_fitments.all()
                if fitment.engine.power_kW is not None
            ]
            power_outputs.extend(
                {
                    "type": "electric_motor",
                    "powerKw": fitment.e_motor.power_kW,
                    "quantity": fitment.quantity,
                }
                for fitment in powertrain.motor_fitments.all()
            )
            if power_outputs:
                serialized_powertrain["powerOutputs"] = power_outputs
            configuration["powertrain"] = serialized_powertrain
        else:
            configuration["powertrain"] = None

        if obj.transmissionId_id:
            configuration["transmission"] = {
                "name": obj.transmissionId.name,
                "type": obj.transmissionId.type,
                "gears": obj.transmissionId.gears,
            }
        return configuration

    def to_representation(self, instance):
        return serializers.ModelSerializer.to_representation(self, instance)


class CollectionSerializer(serializers.ModelSerializer):
    vehicleCount = serializers.IntegerField(source="vehicle_count", read_only=True)

    class Meta:
        model = Collection
        fields = ("id", "title", "slug", "description", "vehicleCount")


class CollectionVehicleSerializer(serializers.ModelSerializer):
    vehicle = VehicleSummarySerializer(read_only=True)
    editorialNote = serializers.CharField(
        source="editorial_note", read_only=True, allow_blank=True
    )

    class Meta:
        model = CollectionVehicle
        fields = ("position", "editorialNote", "vehicle")


class CollectionDetailSerializer(CollectionSerializer):
    vehicles = CollectionVehicleSerializer(source="items", many=True, read_only=True)

    class Meta(CollectionSerializer.Meta):
        fields = CollectionSerializer.Meta.fields + ("vehicles",)
