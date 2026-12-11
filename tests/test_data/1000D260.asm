; ---- 1000D260 ----
?_1456:
    push ebx
    mov ebx, dword [esp+8H]
    push esi
    push edi
    cmp dword [ebx+10H], -1
    jnz ?_1457
    pop edi
    pop esi
    mov eax, 1
    pop ebx
    ret
