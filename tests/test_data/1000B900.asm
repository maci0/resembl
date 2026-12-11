; ---- 1000B900 ----
?_1232:
    mov dl, byte [ebx+5H]
    xor ecx, ecx
    mov eax, ?_5700
?_1233: cmp byte [eax], dl
    jz ?_1234
    add eax, 24
    inc ecx
    cmp eax, ?_5735
    jl ?_1233
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
