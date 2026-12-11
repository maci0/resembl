; ---- 10003E1C ----
?_0345:
    mov ecx, dword [esp+14H]
    push 0
    add eax, ebx
    push edi
    push esi
    mov dword [esi+2CH], eax
    mov dword [esi+38H], ecx
    mov dword [esi], 0
    call ?_0336
    add esp, 12
    mov eax, esi
    pop edi
    pop esi
    pop ebx
    ret
