; ---- 10008AD0 ----
?_0883:
    cmp dword [esi], 0
    jnz ?_0884
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967196
    pop ebx
    add esp, 8
    ret
