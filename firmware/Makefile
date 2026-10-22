# IMU heater rig firmware (DM-MC02, STM32H723VGT6).
#   make            -> build/imu_heater_rig.{elf,hex,bin}
#   make clean
# Needs arm-none-eabi-gcc (tested 13.2) and GNU make; on Windows, run in WSL.

TARGET = imu_heater_rig
BUILD_DIR = build
OPT = -O2
PREFIX = arm-none-eabi-

CC = $(PREFIX)gcc
AS = $(PREFIX)gcc -x assembler-with-cpp
CP = $(PREFIX)objcopy
SZ = $(PREFIX)size

HAL = Drivers/STM32H7xx_HAL_Driver/Src
C_SOURCES = \
Core/Src/main.c \
Core/Src/stm32h7xx_it.c \
Core/Src/system_stm32h7xx.c \
Core/Src/syscalls.c \
App/rig.c \
App/hw.c \
App/link.c \
App/bmi088.c \
App/boost.c \
App/controllers.c \
$(HAL)/stm32h7xx_hal.c \
$(HAL)/stm32h7xx_hal_cortex.c \
$(HAL)/stm32h7xx_hal_rcc.c \
$(HAL)/stm32h7xx_hal_rcc_ex.c \
$(HAL)/stm32h7xx_hal_pwr.c \
$(HAL)/stm32h7xx_hal_pwr_ex.c \
$(HAL)/stm32h7xx_hal_gpio.c \
$(HAL)/stm32h7xx_hal_flash.c \
$(HAL)/stm32h7xx_hal_flash_ex.c \
$(HAL)/stm32h7xx_hal_dma.c \
$(HAL)/stm32h7xx_hal_dma_ex.c \
$(HAL)/stm32h7xx_hal_exti.c \
$(HAL)/stm32h7xx_hal_spi.c \
$(HAL)/stm32h7xx_hal_spi_ex.c \
$(HAL)/stm32h7xx_hal_tim.c \
$(HAL)/stm32h7xx_hal_tim_ex.c \
$(HAL)/stm32h7xx_hal_uart.c \
$(HAL)/stm32h7xx_hal_uart_ex.c \
$(HAL)/stm32h7xx_hal_adc.c \
$(HAL)/stm32h7xx_hal_adc_ex.c \
$(HAL)/stm32h7xx_hal_iwdg.c

ASM_SOURCES = startup_stm32h723xx.s

MCU = -mcpu=cortex-m7 -mthumb -mfpu=fpv5-d16 -mfloat-abi=hard
C_DEFS = -DUSE_PWR_LDO_SUPPLY -DUSE_HAL_DRIVER -DSTM32H723xx
C_INCLUDES = \
-ICore/Inc \
-IApp \
-IDrivers/STM32H7xx_HAL_Driver/Inc \
-IDrivers/STM32H7xx_HAL_Driver/Inc/Legacy \
-IDrivers/CMSIS/Device/ST/STM32H7xx/Include \
-IDrivers/CMSIS/Include

CFLAGS = $(MCU) $(C_DEFS) $(C_INCLUDES) $(OPT) -g -Wall -Wextra -Wno-unused-parameter \
         -fdata-sections -ffunction-sections -MMD -MP
ASFLAGS = $(MCU) $(OPT) -Wall -fdata-sections -ffunction-sections

LDSCRIPT = STM32H723XG_FLASH.ld
LDFLAGS = $(MCU) -specs=nano.specs -specs=nosys.specs -T$(LDSCRIPT) -lc -lm \
          -Wl,-Map=$(BUILD_DIR)/$(TARGET).map,--cref -Wl,--gc-sections -Wl,--no-warn-rwx-segments

all: $(BUILD_DIR)/$(TARGET).elf $(BUILD_DIR)/$(TARGET).hex $(BUILD_DIR)/$(TARGET).bin

OBJECTS = $(addprefix $(BUILD_DIR)/,$(notdir $(C_SOURCES:.c=.o)))
OBJECTS += $(addprefix $(BUILD_DIR)/,$(notdir $(ASM_SOURCES:.s=.o)))
vpath %.c $(sort $(dir $(C_SOURCES)))
vpath %.s $(sort $(dir $(ASM_SOURCES)))

$(BUILD_DIR)/%.o: %.c Makefile | $(BUILD_DIR)
	$(CC) -c $(CFLAGS) $< -o $@

$(BUILD_DIR)/%.o: %.s Makefile | $(BUILD_DIR)
	$(AS) -c $(ASFLAGS) $< -o $@

$(BUILD_DIR)/$(TARGET).elf: $(OBJECTS) Makefile
	$(CC) $(OBJECTS) $(LDFLAGS) -o $@
	$(SZ) $@

$(BUILD_DIR)/%.hex: $(BUILD_DIR)/%.elf
	$(CP) -O ihex $< $@

$(BUILD_DIR)/%.bin: $(BUILD_DIR)/%.elf
	$(CP) -O binary -S $< $@

$(BUILD_DIR):
	mkdir -p $@

clean:
	rm -rf $(BUILD_DIR)

-include $(wildcard $(BUILD_DIR)/*.d)

.PHONY: all clean
