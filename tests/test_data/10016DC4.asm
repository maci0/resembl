; ---- 10016DC4 ----
?_2571:
    mov edx, dword [esp+220H]
    mov ecx, dword [eax+0EH]
    add ecx, edx
    pop edi
    mov dword [eax+0EH], ecx
    mov eax, dword [esp+4H]
    pop esi
    add esp, 524
    ret
