; ---- 1000B8B4 ----
?_1228:
    mov dl, byte [ebx+4H]
    xor ecx, ecx
    mov eax, ?_5700
?_1229: cmp byte [eax], dl
    jz ?_1230
    add eax, 24
    inc ecx
    cmp eax, ?_5735
    jl ?_1229
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
