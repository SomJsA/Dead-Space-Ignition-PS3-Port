/* Platform feasibility only: this does not run the game or prove ARM FP parity. */
#define _GNU_SOURCE
#include <vulkan/vulkan.h>
#include <errno.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#define CHECK(call) do { VkResult r_ = (call); if (r_ != VK_SUCCESS) { \
    fprintf(stderr, "%s: VkResult=%d\n", #call, r_); return 1; } } while (0)

int main(void)
{
    const size_t arena_size = UINT64_C(0x100010000);
    uint8_t *arena = mmap(NULL, arena_size, PROT_READ | PROT_WRITE,
                         MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    if (arena == MAP_FAILED) { perror("guest-sized mmap"); return 1; }
    const uint64_t offsets[] = {0, 0x10000, 0x1fffffff, 0xe0000000, 0xffffffff, 0x10000ffff};
    for (size_t i = 0; i < sizeof offsets / sizeof *offsets; ++i) {
        if (arena[offsets[i]] != 0) return 2;
        arena[offsets[i]] = (uint8_t)(0x51 + i);
    }
    for (size_t i = 0; i < sizeof offsets / sizeof *offsets; ++i)
        if (arena[offsets[i]] != (uint8_t)(0x51 + i)) return 3;
    if (munmap(arena, arena_size)) { perror("munmap"); return 4; }

    VkApplicationInfo app = {.sType=VK_STRUCTURE_TYPE_APPLICATION_INFO,
        .pApplicationName="DSIgnition Android platform probe", .apiVersion=VK_API_VERSION_1_0};
    VkInstanceCreateInfo ici = {.sType=VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo=&app};
    VkInstance instance;
    CHECK(vkCreateInstance(&ici, NULL, &instance));
    uint32_t device_count = 0;
    CHECK(vkEnumeratePhysicalDevices(instance, &device_count, NULL));
    if (!device_count) return 5;
    VkPhysicalDevice *physical = calloc(device_count, sizeof *physical);
    if (!physical) return 6;
    CHECK(vkEnumeratePhysicalDevices(instance, &device_count, physical));
    VkPhysicalDevice gpu = physical[0];
    free(physical);
    VkPhysicalDeviceProperties properties;
    VkPhysicalDeviceFeatures features;
    VkPhysicalDeviceMemoryProperties memory;
    vkGetPhysicalDeviceProperties(gpu, &properties);
    vkGetPhysicalDeviceFeatures(gpu, &features);
    vkGetPhysicalDeviceMemoryProperties(gpu, &memory);
    uint32_t family_count = 0;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &family_count, NULL);
    VkQueueFamilyProperties *families = calloc(family_count, sizeof *families);
    if (!families) return 7;
    vkGetPhysicalDeviceQueueFamilyProperties(gpu, &family_count, families);
    uint32_t family = UINT32_MAX;
    for (uint32_t i=0; i<family_count; ++i)
        if (families[i].queueCount && (families[i].queueFlags & VK_QUEUE_GRAPHICS_BIT)) { family=i; break; }
    free(families);
    if (family == UINT32_MAX) return 8;
    float priority = 1;
    VkDeviceQueueCreateInfo qci = {.sType=VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO,
        .queueFamilyIndex=family, .queueCount=1, .pQueuePriorities=&priority};
    VkDeviceCreateInfo dci = {.sType=VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO,
        .queueCreateInfoCount=1, .pQueueCreateInfos=&qci};
    VkDevice device;
    CHECK(vkCreateDevice(gpu, &dci, NULL, &device));
    VkQueue queue;
    vkGetDeviceQueue(device, family, 0, &queue);
    VkBufferCreateInfo bci = {.sType=VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO,
        .size=4096, .usage=VK_BUFFER_USAGE_TRANSFER_DST_BIT, .sharingMode=VK_SHARING_MODE_EXCLUSIVE};
    VkBuffer buffer;
    CHECK(vkCreateBuffer(device, &bci, NULL, &buffer));
    VkMemoryRequirements requirements;
    vkGetBufferMemoryRequirements(device, buffer, &requirements);
    uint32_t type = UINT32_MAX;
    for (uint32_t i=0; i<memory.memoryTypeCount; ++i)
        if ((requirements.memoryTypeBits & (1u<<i)) &&
            (memory.memoryTypes[i].propertyFlags & (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) ==
             (VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT|VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)) { type=i; break; }
    if (type == UINT32_MAX) { fprintf(stderr,"No coherent host-visible memory\n"); return 9; }
    VkMemoryAllocateInfo mai = {.sType=VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO,
        .allocationSize=requirements.size, .memoryTypeIndex=type};
    VkDeviceMemory allocation;
    CHECK(vkAllocateMemory(device, &mai, NULL, &allocation));
    CHECK(vkBindBufferMemory(device, buffer, allocation, 0));
    uint32_t *mapped;
    CHECK(vkMapMemory(device, allocation, 0, VK_WHOLE_SIZE, 0, (void**)&mapped));
    memset(mapped, 0, 4096);
    VkCommandPoolCreateInfo pci = {.sType=VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .queueFamilyIndex=family};
    VkCommandPool pool;
    CHECK(vkCreateCommandPool(device, &pci, NULL, &pool));
    VkCommandBufferAllocateInfo cai = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO,
        .commandPool=pool, .level=VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount=1};
    VkCommandBuffer command;
    CHECK(vkAllocateCommandBuffers(device, &cai, &command));
    VkCommandBufferBeginInfo begin = {.sType=VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
        .flags=VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    CHECK(vkBeginCommandBuffer(command, &begin));
    vkCmdFillBuffer(command, buffer, 0, 4096, 0x1234abcd);
    VkMemoryBarrier barrier = {.sType=VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask=VK_ACCESS_TRANSFER_WRITE_BIT, .dstAccessMask=VK_ACCESS_HOST_READ_BIT};
    vkCmdPipelineBarrier(command, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_HOST_BIT,
        0, 1, &barrier, 0, NULL, 0, NULL);
    CHECK(vkEndCommandBuffer(command));
    VkFenceCreateInfo fci = {.sType=VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    VkFence fence;
    CHECK(vkCreateFence(device, &fci, NULL, &fence));
    VkSubmitInfo submit = {.sType=VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount=1, .pCommandBuffers=&command};
    CHECK(vkQueueSubmit(queue, 1, &submit, fence));
    CHECK(vkWaitForFences(device, 1, &fence, VK_TRUE, UINT64_C(5000000000)));
    for (unsigned i=0; i<1024; ++i) if (mapped[i] != 0x1234abcd) return 10;
    printf("{\"state\":\"native_platform_probe_passed\",\"pointer_bits\":%zu,"
        "\"page_size\":%ld,\"guest_arena_bytes\":%zu,\"arena_sparse_checks\":6,"
        "\"gpu\":\"%s\",\"vulkan\":\"%u.%u.%u\",\"graphics_queue\":%u,"
        "\"texture_compression_bc\":%u,\"shader_int64\":%u,\"shader_float64\":%u,"
        "\"max_storage_buffer_bytes\":%u,\"gpu_fill_readback_words\":1024,\"game_executed\":false}\n",
        8*sizeof(void*), sysconf(_SC_PAGESIZE), arena_size, properties.deviceName,
        VK_VERSION_MAJOR(properties.apiVersion),VK_VERSION_MINOR(properties.apiVersion),VK_VERSION_PATCH(properties.apiVersion),
        family, features.textureCompressionBC, features.shaderInt64, features.shaderFloat64,
        properties.limits.maxStorageBufferRange);
    vkUnmapMemory(device, allocation);
    vkDestroyFence(device, fence, NULL);
    vkDestroyCommandPool(device, pool, NULL);
    vkDestroyBuffer(device, buffer, NULL);
    vkFreeMemory(device, allocation, NULL);
    vkDestroyDevice(device, NULL);
    vkDestroyInstance(instance, NULL);
    return 0;
}
