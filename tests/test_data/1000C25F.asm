; ---- 1000C25F ----
?_1291:
    xor eax, eax
    ret
ALIGN 4
?_1292:
    dd ?_1287
    dd ?_1288
    dd ?_1289
    dd ?_1290
ALIGN 16
?_1293: push esi
    push edi
    mov edi, dword [esp+10H]
    xor esi, esi
    lea eax, [edi+0CH]
?_1294: cmp dword [eax], 0
    jz ?_1295
    inc esi
    add eax, 8
    cmp esi, 6
    jl ?_1294
    pop edi
    xor eax, eax
    pop esi
    ret
