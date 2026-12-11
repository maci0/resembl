; ---- 1000C636 ----
?_1324:
    lea ecx, [eax+eax*2]
    lea edx, [ecx+ecx*4]
    lea ecx, [eax+edx*4]
    mov edx, 14
    shl ecx, 2
    lea eax, [?_5252+ecx]
?_1325: fld dword [eax-4H]
    fmul qword [?_4922]
    fstp dword [eax]
    add eax, 12
    dec edx
    jnz ?_1325
    mov byte [?_5253+ecx], 1
    lea eax, [?_5251+ecx]
    pop ebx
    ret
    nop
    nop
    nop
?_1326: mov edx, dword [esp+4H]
    xor ecx, ecx
    mov eax, ?_5254
?_1327: cmp dword [eax], edx
    jz ?_1328
    add eax, 92
    inc ecx
    cmp eax, ?_5255
    jl ?_1327
    xor eax, eax
    ret
