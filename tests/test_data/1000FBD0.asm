; ---- 1000FBD0 ----
?_1795:
    mov eax, dword [esp+8H]
    xor ecx, ecx
    cmp eax, ecx
    jz ?_1796
    mov byte [eax], 1
    mov byte [eax+1H], cl
    mov dword [eax+6H], ecx
?_1796: xor eax, eax
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
