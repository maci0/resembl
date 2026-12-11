; ---- 1001A772 ----
?_3102:
    push esi
    call ?_3108
    mov ecx, dword [esp+8H]
    xor esi, esi
    mov dword [eax], ecx
    mov eax, ?_5441
?_3103: cmp ecx, dword [eax]
    jz ?_3104
    add eax, 8
    inc esi
    cmp eax, ?_5443
    jl ?_3103
    cmp ecx, 19
    jc ?_3105
    cmp ecx, 36
    ja ?_3105
    call ?_3107
    mov dword [eax], 13
    pop esi
    ret
?_3104: call ?_3107
    mov ecx, dword [?_5442+esi*8]
    pop esi
    mov dword [eax], ecx
    ret
