; ---- 10008AE2 ----
?_0884:
    mov ecx, dword [esp+24H]
    test ecx, ecx
    jnz ?_0886
?_0885: pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    add esp, 8
    ret
